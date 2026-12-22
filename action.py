import cv2,time,os,random,sys,mss,copy,subprocess,pyautogui
import numpy
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)
from PyQt6.QtGui import QIntValidator

#global variables
devices_tab=[None]
adb_enable=[False]
adb_path=None
scalar=False
scaling_factor=1
monitor=None
#截屏，并裁剪以加速
upleft = (0, 0)
downright = (1136, 700)
#默认桌面版
if sys.platform=='darwin':
    scalar=True
    scaling_factor=1/2
else:
    scalar=False
    scaling_factor=1
a,b = upleft
c,d = downright
monitor = {"top": b, "left": a, "width": c, "height": d}

#initialization thread
def init_thread_variable(nthread):
    global devices_tab,adb_enable
    devices_tab=[None]*nthread
    adb_enable=[False]*nthread


def parse_adb_devices(output):
    """Return usable device IDs from the output of ``adb devices``."""
    devices = []
    for line in output.splitlines()[1:]:
        fields = line.split()
        if len(fields) == 2 and fields[1] != 'offline':
            devices.append(fields[0])
    return devices


class AdbDeviceDisconnected(RuntimeError):
    """Raised when an ADB command reports that its selected device is missing."""


def _device_not_found(output, device):
    output = output.lower()
    device = device.lower()
    return any(
        message in output
        for message in (
            f"device '{device}' not found",
            f'device "{device}" not found',
            f'device {device} not found',
        )
    )


def _disconnect_adb_device(device):
    try:
        result = subprocess.run(
            [adb_path, 'disconnect', device],
            shell=False,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        return f'；执行 adb disconnect 失败：{error}'

    if result.returncode != 0:
        output = (result.stdout + result.stderr).decode('utf-8', errors='replace').strip()
        if output:
            return f'；adb disconnect 返回错误：{output}'
    return ''


def _run_device_adb(thread_id, arguments, **kwargs):
    device = devices_tab[thread_id]
    command = [adb_path, '-s', device, *arguments]
    result = subprocess.run(command, shell=False, capture_output=True, **kwargs)
    output = (result.stdout + result.stderr).decode('utf-8', errors='replace')
    if not _device_not_found(output, device):
        return result

    disconnect_error = _disconnect_adb_device(device)
    adb_enable[thread_id] = False
    devices_tab[thread_id] = None
    raise AdbDeviceDisconnected(
        f'ADB设备 {device} 已丢失，脚本已停止并尝试断开连接{disconnect_error}'
    )


class DeviceSelectionDialog(QDialog):
    def __init__(
        self,
        parent,
        adb_path,
        devices,
        saved_ports=None,
        save_port=None,
        delete_saved_port=None,
    ):
        super().__init__(parent)
        self.adb_path = adb_path
        self.saved_ports = list(saved_ports or [])
        self.save_port = save_port
        self.delete_saved_port = delete_saved_port
        self.selected_device = None
        self.setWindowTitle('选择安卓设备')

        self.device_list = QListWidget()
        self.device_list.addItems(devices)
        self.active_device_list = self.device_list
        self.device_list.itemClicked.connect(
            lambda _item: self._activate_device_list(self.device_list)
        )
        self.device_list.currentItemChanged.connect(
            lambda current, _previous: self._activate_device_list(self.device_list)
            if current is not None else None
        )
        self.device_list.itemDoubleClicked.connect(self._select_device)

        self.saved_device_list = QListWidget()
        self.saved_device_list.addItems(
            [f'127.0.0.1:{port}' for port in self.saved_ports]
        )
        self.saved_device_list.itemClicked.connect(
            lambda _item: self._activate_device_list(self.saved_device_list)
        )
        self.saved_device_list.currentItemChanged.connect(
            lambda current, _previous: self._activate_device_list(self.saved_device_list)
            if current is not None else None
        )
        self.saved_device_list.itemDoubleClicked.connect(self._select_device)

        self.port_input = QLineEdit()
        self.port_input.setPlaceholderText('输入新端口，例如 16384')
        self.port_input.setValidator(QIntValidator(0, 65535, self))
        self.connect_port_button = QPushButton('连接端口')
        self.connect_port_button.clicked.connect(self._connect_port)

        self.status_label = QLabel('选择设备，或输入新端口连接')
        self.select_button = QPushButton('连接选中设备')
        self.select_button.clicked.connect(self._select_device)
        self.delete_saved_button = QPushButton('删除已保存设备')
        self.delete_saved_button.clicked.connect(self._delete_saved_device)
        self.delete_saved_button.setEnabled(delete_saved_port is not None)
        cancel_button = QPushButton('取消')
        cancel_button.clicked.connect(self.reject)

        port_layout = QHBoxLayout()
        port_layout.addWidget(self.port_input)
        port_layout.addWidget(self.connect_port_button)
        button_layout = QHBoxLayout()
        button_layout.addWidget(self.select_button)
        button_layout.addWidget(cancel_button)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('检测到的设备'))
        layout.addWidget(self.device_list)
        layout.addWidget(QLabel('以前连接过的设备'))
        layout.addWidget(self.saved_device_list)
        layout.addWidget(self.delete_saved_button)
        layout.addLayout(port_layout)
        layout.addWidget(self.status_label)
        layout.addLayout(button_layout)

    def _activate_device_list(self, device_list):
        self.active_device_list = device_list

    def _select_device(self):
        item = self.active_device_list.currentItem()
        if item is None:
            self.status_label.setText('请先选择一个设备')
            return
        device = item.text()
        if self.active_device_list is self.saved_device_list:
            if not self._try_connect_device(device):
                return
        self.selected_device = device
        self.accept()

    def _try_connect_device(self, device):
        try:
            result = subprocess.run(
                [self.adb_path, 'connect', device],
                shell=False,
                capture_output=True,
                check=False,
            )
        except OSError as error:
            self.status_label.setText(f'ADB连接失败：{error}')
            return False
        output = (result.stdout + result.stderr).decode('utf-8', errors='replace').strip()
        if _device_not_found(output, device):
            disconnect_error = _disconnect_adb_device(device)
            self.status_label.setText(
                f'ADB设备 {device} 已丢失，已尝试断开连接{disconnect_error}'
            )
            return False
        if output:
            self.status_label.setText(output)

        try:
            devices_result = subprocess.run(
                [self.adb_path, 'devices'],
                shell=False,
                capture_output=True,
                check=False,
            )
        except OSError as error:
            self.status_label.setText(f'ADB检测失败：{error}')
            return False
        devices_output = devices_result.stdout.decode('utf-8', errors='replace')
        if device not in parse_adb_devices(devices_output):
            self.status_label.setText(f'连接失败：未检测到 {device}')
            return False

        return True

    def _connect_port(self):
        port = self.port_input.text()
        if not port:
            self.status_label.setText('请输入端口')
            return

        device = f'127.0.0.1:{port}'
        if not self._try_connect_device(device):
            return

        if self.save_port is not None and port not in self.saved_ports:
            try:
                self.save_port(port)
            except OSError as error:
                QMessageBox.warning(self, '保存端口失败', f'ADB已连接，但端口未能保存：{error}')
            else:
                self.saved_ports.append(port)
                self.saved_device_list.addItem(device)
        self.selected_device = device
        self.accept()

    def _delete_saved_device(self):
        item = self.saved_device_list.currentItem()
        if item is None:
            self.status_label.setText('请先选择要删除的已保存设备')
            return
        port = item.text().rsplit(':', 1)[-1]
        if self.delete_saved_port is not None:
            try:
                self.delete_saved_port(port)
            except OSError as error:
                QMessageBox.warning(self, '删除设备失败', f'无法删除已保存设备：{error}')
                return
        self.saved_device_list.takeItem(self.saved_device_list.row(item))
        self.saved_ports.remove(port)
        if self.active_device_list is self.saved_device_list:
            self.active_device_list = self.device_list


def startup(window):
    global scalar,scaling_factor,monitor,adb_enable,adb_path,devices_tab
    thread_id=window.tabWidget.currentIndex()
    textBrowser=window.tab[thread_id].textBrowser
    pushButton_restart=window.tab[thread_id].pushButton_restart
    #检测ADB
    if sys.platform=='win32':
        textBrowser.append('检测模拟器')
        path_list = ["C:\\Program Files\\Netease\\MuMuPlayer-12.0\\shell\\adb.exe", "C:\\Program Files\\Netease\\MuMu\\nx_main\\adb.exe", "C:\\leidian\\LDPlayer9\\adb.exe"]
        for id_path in path_list:
            #textBrowser.append('搜索'+id_path)
            if os.path.isfile(id_path):
                adb_path=id_path
                if 'MuMu' in id_path:
                    textBrowser.append('检测到MuMu模拟器')
                elif 'LD' in id_path:
                    textBrowser.append('检测到雷电模拟器')
        
        if adb_path==None:
            #无模拟器
            textBrowser.append('未找到ADB安装路径，尝试使用PATH启动ADB')
            adb_path='adb'
            out=''
    else:
        adb_path='adb'

    if len(adb_path)>0:
        comm=[adb_path,'devices']
        #textBrowser.append(comm)
        try:
            #out=subprocess.run(comm,capture_output=True,timeout=1)
            out=subprocess.run(comm,shell=False,capture_output=True,check=False)
            out=out.stdout.decode('utf-8', errors='replace')
        except OSError:
            textBrowser.append('ADB error')
            out=''
        textBrowser.append(out)
    else:
        out=''
    devices = parse_adb_devices(out)

    dialog = DeviceSelectionDialog(
        window,
        adb_path,
        devices,
        saved_ports=window.saved_adb_ports,
        save_port=window.save_adb_port,
        delete_saved_port=window.delete_saved_adb_port,
    )
    if dialog.exec() == QDialog.DialogCode.Accepted:
        device = dialog.selected_device
    else:
        device = None

    if device is not None:
        textBrowser.append('监测到ADB设备，默认使用安卓截图')
        devices_tab[thread_id]=device
        adb_enable[thread_id]=True
        #change resolution
        try:
            screen=screenshot(thread_id)
        except AdbDeviceDisconnected as error:
            textBrowser.append(str(error))
            window.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
            pushButton_restart.setText('连接ADB')
            return
        if not (isinstance(screen, int) and screen == -1):
            w=screen.shape[0]
            h=screen.shape[1]
            textBrowser.append(f'使用设备：{device}')
            window.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：{device}')
            pushButton_restart.setText('断开ADB')
        else:
            #截屏失败
            textBrowser.append('截屏失败，断开ADB')
            devices_tab[thread_id]=None
            adb_enable[thread_id]=False
            return
        textBrowser.append(f'原始分辨率：{w}x{h}')
        if (w==640 and h==1136) or (h==640 and w==1136):
            textBrowser.append('无需修改分辨率')
        else:
            if w>h:
                try:
                    _run_device_adb(thread_id, ["shell", "wm", "size", "1136x640"])
                except AdbDeviceDisconnected as error:
                    textBrowser.append(str(error))
                    window.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
                    pushButton_restart.setText('连接ADB')
                    return
                textBrowser.append('修改成桌面版分辨率: 1136x640')
            elif w<=h:
                try:
                    _run_device_adb(thread_id, ["shell", "wm", "size", "640x1136"])
                except AdbDeviceDisconnected as error:
                    textBrowser.append(str(error))
                    window.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
                    pushButton_restart.setText('连接ADB')
                    return
                textBrowser.append('修改成桌面版分辨率: 640x1136')
    else:
        textBrowser.append('未监测到ADB设备，默认使用桌面版')
        textBrowser.append('请把桌面版窗口移动到第一个屏幕的左上角')
        adb_enable[thread_id]=False
        pyautogui.FAILSAFE=False

    #检测系统
    if sys.platform=='darwin' and not adb_enable[thread_id]:
        scalar=True
        scaling_factor=1/2
    else:
        scalar=False
        scaling_factor=1

    #截屏，并裁剪以加速
    upleft = (0, 0)
    if scalar==True:
        downright = (1136,750)
    else:
        downright = (1136, 700)
    a,b = upleft
    c,d = downright
    monitor = {"top": b, "left": a, "width": c, "height": d}

def reset_resolution(window):
    global adb_enable, devices_tab, adb_path
    thread_id = window.tabWidget.currentIndex()
    textBrowser=window.tab[thread_id].textBrowser
    pushButton_restart=window.tab[thread_id].pushButton_restart
    if adb_enable[thread_id]:
        textBrowser.append('重置安卓分辨率')
        try:
            _run_device_adb(thread_id, ["shell", "wm", "size", "reset"])
        except AdbDeviceDisconnected as error:
            textBrowser.append(str(error))
        #remove device info
        devices_tab[thread_id]=None
        adb_enable[thread_id]=False
        #日志更新
        textBrowser.append('已断开连接')
        window.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
        pushButton_restart.setText('连接ADB')

def screenshot(thread_id):
    #ADB截屏
    if adb_enable[thread_id]:
        if not devices_tab[thread_id]:
            return -1
        #隐藏终端窗口
        if sys.platform=='win32':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            creationflags = subprocess.CREATE_NO_WINDOW
            invisibledict = {
                "startupinfo": startupinfo,
                "creationflags": creationflags,
                "start_new_session": True,
            }
            image_bytes = _run_device_adb(
                thread_id, ["exec-out", "screencap", "-p"], **invisibledict
            ).stdout
        else:
            image_bytes = _run_device_adb(
                thread_id, ["exec-out", "screencap", "-p"]
            ).stdout
        image_array=numpy.frombuffer(image_bytes, numpy.uint8)
        #sometime numpy returns empty
        if image_array.size != 0:
            screen=cv2.imdecode(image_array,cv2.IMREAD_COLOR)
        else:
            screen=None
        if screen is None:
            image_bytes = image_bytes.replace(b'\r\n', b'\n')
            image_array=numpy.frombuffer(image_bytes, numpy.uint8)
            if image_array.size == 0:
                #截图失败
                return -1
            else:
                screen = cv2.imdecode(image_array,cv2.IMREAD_COLOR)
    else:
        #桌面版截屏
        with mss.mss() as sct:
            if scalar:
                #{"top": b, "left": a, "width": c, "height": d}
                #shrink monitor to half due to macOS default DPI scaling
                monitor2=copy.deepcopy(monitor)
                monitor2["width"]=int(monitor2["width"]*scaling_factor)
                monitor2["height"]=int(monitor2["height"]*scaling_factor)
                screen=sct.grab(monitor2)
                #mss.tools.to_png(screen.rgb, screen.size, output="screenshot.png")
                screen = numpy.array(screen)
                #textBrowser.append('Screen size: ',screen.shape)
                #MuMu助手默认拉伸4/3倍
                screen = cv2.resize(screen, (int(screen.shape[1]*0.75), int(screen.shape[0]*0.75)),
                                    interpolation = cv2.INTER_LINEAR)
            else:
                screen = numpy.array(sct.grab(monitor))

    #all else failed
    if screen is None:
        return screen
    screen = cv2.cvtColor(screen, cv2.COLOR_BGR2RGB)
    return screen

#在背景查找目标图片，并返回查找到的结果坐标列表，target是背景，want是要找目标
def locate(target,want, show=bool(0), msg=bool(0)):
    loc_pos=[]
    want,treshold,c_name=want[0],want[1],want[2]
    if target is None:
        return loc_pos

    target_height,target_width=target.shape[:2]
    want_height,want_width=want.shape[:2]
    if want_height > target_height or want_width > target_width:
        return loc_pos

    def full_match(search_target, search_want, threshold):
        result=cv2.matchTemplate(search_target,search_want,cv2.TM_CCOEFF_NORMED)
        return numpy.where(result>=threshold)

    location=None
    coarse_scale=0.5
    can_prefilter = (
        target_width * target_height >= want_width * want_height * 4
        and int(want_width * coarse_scale) >= 8
        and int(want_height * coarse_scale) >= 8
    )
    if can_prefilter:
        coarse_target=cv2.resize(
            target,
            (int(target_width * coarse_scale), int(target_height * coarse_scale)),
            interpolation=cv2.INTER_AREA,
        )
        coarse_want=cv2.resize(
            want,
            (int(want_width * coarse_scale), int(want_height * coarse_scale)),
            interpolation=cv2.INTER_AREA,
        )
        coarse_result=cv2.matchTemplate(coarse_target,coarse_want,cv2.TM_CCOEFF_NORMED)
        coarse_location=numpy.where(coarse_result>=max(0.0,treshold-0.05))

        regions=[]
        coarse_x_scale=target_width/coarse_target.shape[1]
        coarse_y_scale=target_height/coarse_target.shape[0]
        for coarse_x,coarse_y in zip(coarse_location[1],coarse_location[0]):
            center_x=int((coarse_x+coarse_want.shape[1]/2)*coarse_x_scale)
            center_y=int((coarse_y+coarse_want.shape[0]/2)*coarse_y_scale)
            left=max(0,center_x-int(want_width*1.5))
            right=min(target_width,center_x+int(want_width*1.5))
            top=max(0,center_y-int(want_height*1.5))
            bottom=min(target_height,center_y+int(want_height*1.5))
            if right-left >= want_width and bottom-top >= want_height:
                regions.append((left,top,right,bottom))

        # Coarse matches for the same object often overlap. Merge those regions
        # before the expensive full-resolution matchTemplate call.
        merged_regions=[]
        remaining_regions=sorted(regions)
        while remaining_regions:
            region=remaining_regions.pop(0)
            changed=True
            while changed:
                changed=False
                left,top,right,bottom=region
                for index,(other_left,other_top,other_right,other_bottom) in enumerate(remaining_regions):
                    if (left < other_right and right > other_left and
                            top < other_bottom and bottom > other_top):
                        region=(
                            min(left,other_left),
                            min(top,other_top),
                            max(right,other_right),
                            max(bottom,other_bottom),
                        )
                        remaining_regions.pop(index)
                        changed=True
                        break
            merged_regions.append(region)

        for left,top,right,bottom in merged_regions:
            region=target[top:bottom,left:right]
            region_location=full_match(region,want,treshold)
            for y,x in zip(region_location[0],region_location[1]):
                if location is None:
                    location=numpy.array([[],[]],dtype=numpy.int64)
                location=numpy.concatenate((
                    location,
                    numpy.array([[y+top],[x+left]],dtype=numpy.int64),
                ),axis=1)

    if location is None or location.size == 0:
        location=full_match(target,want,treshold)
    #textBrowser.append(location)

    if msg:  #显示正式寻找目标名称，调试时开启
        textBrowser.append(c_name,'searching... ')

    h,w=want.shape[:-1] #want.shape[:-1]

    n,ex,ey=1,0,0
    for pt in zip(*location[::-1]):    #其实这里经常是空的
        x,y=pt[0]+int(w/2),pt[1]+int(h/2)
        if abs(x-ex)+abs(y-ey)<15:  #去掉邻近重复的点
            continue
        ex,ey=x,y

        if scalar:
            x,y=int(x*scaling_factor),int(y*scaling_factor)
        else:
            x,y=int(x),int(y)
            
        loc_pos.append([x,y])

    if show:  #在图上显示寻找的结果，调试时开启
        textBrowser.append('Debug: show action.locate')
        cv2.imshow('we get',target)
        cv2.waitKey(0) 
        cv2.destroyAllWindows()

    if len(loc_pos)==0:
        #textBrowser.append(c_name,'not find')
        pass

    return loc_pos


#按【文件内容，匹配精度，名称】格式批量聚聚要查找的目标图片，精度统一为0.95，名称为文件名
def load_imgs(game_name):
    mubiao = {}
    acc=0.95
    # Determine base path: when frozen by PyInstaller, resources are unpacked to _MEIPASS
    if getattr(sys, 'frozen', False):
        base = getattr(sys, '_MEIPASS', os.path.abspath(os.path.dirname(__file__)))
    else:
        base = os.path.abspath(os.path.dirname(__file__))
    path = os.path.join(base, game_name, 'png')
    if not os.path.isdir(path):
        # Fall back to cwd-based path for compatibility
        path = os.path.join(os.getcwd(), game_name, 'png')
    try:
        file_list = os.listdir(path)
    except Exception:
        return mubiao
    for file in file_list:
        if not file.lower().endswith(('.png', '.jpg', '.jpeg')):
            continue
        name = file.split('.')[0]
        file_path = path + '/' + file
        a = [cv2.cvtColor(cv2.imread(file_path),cv2.COLOR_BGR2RGB),acc,name]
        mubiao[name] = a
    return mubiao

#蜂鸣报警器，参数n为鸣叫次数
def alarm(n):
    frequency = 1500
    duration = 500

    if os.name=='nt':
        import winsound
        winsound.Beep(frequency, duration)
    else:
        #os.system('afplay /System/Library/Sounds/Sosumi.aiff')
        sys.stdout.write('\a')
        sys.stdout.flush()

#裁剪图片以缩小匹配范围，screen为原图内容，upleft、downright是目标区域的左上角、右下角坐标
def cut(screen,upleft,downright): 

    a,b=upleft
    c,d=downright
    screen=screen[b:d,a:c]

    return screen

#随机偏移坐标，防止游戏的外挂检测。p是原坐标，w、n是目标图像宽高，返回目标范围内的一个随机坐标
def cheat(p, w, h):
    a,b = p
    if scalar:
        w, h = int(w/3/2), int(h/3/2)
    else:
        w, h = int(w/3), int(h/3)
    if h<0:
        h=1
    c,d = random.randint(-w, w),random.randint(-h, h)
    e,f = a + c, b + d
    y = [e, f]
    return(y)

# 点击屏幕，参数pos为目标坐标
def touch(pos,thread_id):
    x, y = pos
    if adb_enable[thread_id]:
        _run_device_adb(
            thread_id, ["shell", "input", "tap", str(x), str(y)]
        )
    else:
        pyautogui.click(pos)




def swipe(pos,thread_id,dx,dy):
    x, y = pos
    x1=x+dx
    y1=y+dy
    
    if adb_enable[thread_id]:
        _run_device_adb(
            thread_id,
            ["shell", "input", "touchscreen", "swipe", str(x), str(y), str(x1), str(y1)],
        )
    else:
        # Move to the starting point and press the left mouse button
        pyautogui.moveTo(pos)
        pyautogui.mouseDown(button='left')

        # Drag the mouse to the ending point over 1 second
        pyautogui.dragTo(x1, y1, duration=1)

        # Release the left mouse button
        pyautogui.mouseUp(button='left')
