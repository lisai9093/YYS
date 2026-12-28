import argparse
import configparser
import datetime
import importlib
import os
import shutil
import sys
import time
import json
import re
import tempfile
import subprocess
import urllib.request
import urllib.error
from functools import partial
from PyQt6.uic import loadUi
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QVBoxLayout,
    QMessageBox,
    QMainWindow,
    QTabWidget,
    QDialog,
)
from PyQt6.QtCore import QThread, pyqtSignal, QMutex, Qt, QTimer
from PyQt6.QtGui import QIcon
import action

GITHUB_REPOSITORY = 'lisai9093/YYS'
WINDOWS_RELEASE_ASSET = 'YYS-windows.exe'
APP_VERSION = os.environ.get('YYS_VERSION', 'dev')


def resource_path(rel_path: str) -> str:
    """Return absolute path to resource, whether running from source or PyInstaller bundle."""
    if getattr(sys, 'frozen', False):
        # PyInstaller extracts files to _MEIPASS
        base = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    else:
        base = os.path.abspath(os.path.dirname(__file__))
    return os.path.join(base, rel_path)

#global variables
mutex = QMutex()

def version_tuple(version):
    numbers = re.findall(r'\d+', version or '')
    if not numbers:
        return (0,)
    return tuple(int(number) for number in numbers)


class UpdateCheckWorker(QThread):
    result = pyqtSignal(object)
    error = pyqtSignal(str)

    def run(self):
        url = f'https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest'
        request = urllib.request.Request(
            url,
            headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'YYS-Updater'},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                release = json.loads(response.read().decode('utf-8'))
            asset = next(
                (item for item in release.get('assets', [])
                 if item.get('name') == WINDOWS_RELEASE_ASSET),
                None,
            )
            if asset is None:
                self.error.emit(f'最新 Release 中未找到 {WINDOWS_RELEASE_ASSET}')
                return
            if not asset.get('browser_download_url'):
                self.error.emit('最新 Release 未提供可下载地址')
                return
            self.result.emit(release)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as error:
            self.error.emit(str(error))


class UpdateDownloadWorker(QThread):
    finished_download = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, url, destination):
        super().__init__()
        self.url = url
        self.destination = destination

    def run(self):
        request = urllib.request.Request(
            self.url,
            headers={'Accept': 'application/octet-stream', 'User-Agent': 'YYS-Updater'},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response, open(self.destination, 'wb') as output:
                shutil.copyfileobj(response, output)
            self.finished_download.emit(self.destination)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as error:
            try:
                os.remove(self.destination)
            except OSError:
                pass
            self.error.emit(str(error))

####################################################
#多线程
class MyThread(QThread):
    finished = pyqtSignal(int)
    def __init__(self, target=None,textBrowser=None,current_index=None):
        super().__init__()
        self.target = target
        self.textBrowser = textBrowser
        self.current_index = current_index
        self.t_start=time.time()
    
    def run(self):
        if self.target:
            self.target(self.textBrowser,self.current_index)
            self.finished.emit(self.current_index)
####################################################
#主窗口
class MainWindow(QMainWindow):
    def __init__(self,nthread,saved_adb_ports,adb_config_path):
        super().__init__()
        loadUi(resource_path('main.ui'), self)
        self.setWindowTitle(game_name+'脚本 - lisai9093')
        self.saved_adb_ports=saved_adb_ports
        self.adb_config_path=adb_config_path
        self.nthread=nthread
        self.tab=[None]*self.nthread
        self.tabWidget = QTabWidget()
        self.workers = [None]*self.nthread  # Lazy init - create on worker thread
        self.threads = [QThread() for i in range(nthread)]
        self.t_start=[None]*self.nthread
        self.isRunning=[False]*self.nthread
        # Create tabs and load the same UI file into each
        for i in range(self.nthread):
            #GUI
            self.tab[i]=loadUi(resource_path('main.ui'))
            self.tabWidget.addTab(self.tab[i], f'设备{i+1}：桌面版')
            #self.tab[i].pushButton_start.clicked.connect(lambda thread_id=i: self.start_stop(thread_id))
            self.tab[i].pushButton_start.clicked.connect(partial(self.start_stop, thread_id=i))
            self.tab[i].pushButton_clear.clicked.connect(partial(self.click_clear, thread_id=i))
            self.tab[i].pushButton_restart.clicked.connect(partial(self.click_restart, thread_id=i))
            self.tab[i].pushButton_reset.clicked.connect(lambda checked=False, thread_id=i: self.click_reset(thread_id))
            self.tab[i].listWidget.currentItemChanged.connect(partial(self.click_list, thread_id=i))
            self.tab[i].listWidget.itemDoubleClicked.connect(
                lambda _item, thread_id=i: self.start_stop(thread_id)
            )
            self.tab[i].lineEdit.returnPressed.connect(
                lambda thread_id=i: self.start_stop(thread_id)
            )
            #self.tab[i].textBrowser.textChanged.connect(lambda thread_id=i: self.text_changed(thread_id))
            self.tab[i].textBrowser.textChanged.connect(partial(self.text_changed, thread_id=i))
            
            #thread - DON'T initialize workers yet (too slow)
            self.threads[i].start()  # Start empty thread
        
        # Load worker list items asynchronously
        # For now, create a dummy worker just to get the function list
        self.template_worker = game.Worker(0)
        for i in range(self.nthread):
            for item in self.template_worker.func:
                self.tab[i].listWidget.addItem(item['description'])
            
            # Connect worker signals AFTER thread setup
            # Workers will be created lazily on first use
        
        #self.tabWidget.currentChanged.connect(self.tab_changed)
        # Set the tab widget as the central widget
        self.setCentralWidget(self.tabWidget)
        help_menu = self.menuBar().addMenu('帮助')
        update_action = help_menu.addAction('检查更新')
        update_action.triggered.connect(self.check_for_updates)
        #自动检测ADB设备
        action.init_thread_variable(nthread)

    def check_for_updates(self):
        if not getattr(sys, 'frozen', False) or os.name != 'nt':
            QMessageBox.information(self, '检查更新', '自动更新仅适用于打包后的 Windows 可执行文件。')
            return

        self.update_check_worker = UpdateCheckWorker()
        self.update_check_worker.result.connect(self._on_update_release_found)
        self.update_check_worker.error.connect(
            lambda message: QMessageBox.warning(self, '检查更新失败', message)
        )
        self.update_check_worker.start()

    def _on_update_release_found(self, release):
        latest_version = release.get('tag_name', '')
        if version_tuple(latest_version) <= version_tuple(APP_VERSION):
            QMessageBox.information(
                self,
                '检查更新',
                f'当前已是最新版本（{APP_VERSION}）。',
            )
            return

        asset = next(
            item for item in release.get('assets', [])
            if item.get('name') == WINDOWS_RELEASE_ASSET
        )
        answer = QMessageBox.question(
            self,
            '发现新版本',
            f'发现新版本 {latest_version}（当前 {APP_VERSION}）。\n是否下载并更新？',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        descriptor, destination = tempfile.mkstemp(
            prefix='.YYS-update-', suffix='.exe', dir=exe_dir
        )
        os.close(descriptor)
        self.update_download_worker = UpdateDownloadWorker(
            asset['browser_download_url'], destination
        )
        self.update_download_worker.finished_download.connect(self._install_downloaded_update)
        self.update_download_worker.error.connect(
            lambda message: QMessageBox.warning(self, '更新下载失败', message)
        )
        self.update_download_worker.start()

    def _install_downloaded_update(self, downloaded_exe):
        if not os.path.isfile(downloaded_exe):
            QMessageBox.warning(self, '更新失败', '下载的更新文件不存在。')
            return

        current_exe = os.path.abspath(sys.executable)
        old_exe = current_exe + '.old'
        helper_dir = tempfile.mkdtemp(prefix='YYS-updater-')
        helper_path = os.path.join(helper_dir, 'update.ps1')
        helper_script = r'''
param([int]$TargetPID, [string]$App, [string]$NewExe, [string]$OldExe)
$deadline = (Get-Date).AddSeconds(120)
while ((Get-Process -Id $TargetPID -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 250
}
if (Get-Process -Id $TargetPID -ErrorAction SilentlyContinue) {
    exit 1
}
Remove-Item -LiteralPath $OldExe -Force -ErrorAction SilentlyContinue
try {
    Move-Item -LiteralPath $App -Destination $OldExe -Force
    Move-Item -LiteralPath $NewExe -Destination $App -Force
} catch {
    if ((Test-Path -LiteralPath $OldExe) -and !(Test-Path -LiteralPath $App)) {
        Move-Item -LiteralPath $OldExe -Destination $App -Force
    }
    exit 1
}
Start-Process -FilePath $App -WorkingDirectory (Split-Path -Parent $App)
Start-Sleep -Milliseconds 500
Remove-Item -LiteralPath $OldExe -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
'''.lstrip()
        with open(helper_path, 'w', encoding='utf-8') as helper:
            helper.write(helper_script)

        powershell = os.path.join(
            os.environ.get('SystemRoot', r'C:\Windows'),
            r'System32\WindowsPowerShell\v1.0\powershell.exe',
        )
        if not os.path.isfile(powershell):
            powershell = 'powershell.exe'
        try:
            creation_flags = 0x00000008 | 0x08000000
            subprocess.Popen(
                [
                    powershell,
                    '-NoProfile',
                    '-ExecutionPolicy', 'Bypass',
                    '-File', helper_path,
                    '-TargetPID', str(os.getpid()),
                    '-App', current_exe,
                    '-NewExe', downloaded_exe,
                    '-OldExe', old_exe,
                ],
                close_fds=True,
                creationflags=creation_flags,
            )
        except OSError as error:
            QMessageBox.warning(self, '更新失败', f'无法启动更新程序：{error}')
            return

        QApplication.instance().quit()

    def save_adb_port(self, port):
        save_adb_port(self.adb_config_path, port)
        if port not in self.saved_adb_ports:
            self.saved_adb_ports.append(port)

    def delete_saved_adb_port(self, port):
        delete_saved_adb_port(self.adb_config_path, port)
        if port in self.saved_adb_ports:
            self.saved_adb_ports.remove(port)

    #清空日志按键
    def click_clear(self,thread_id):
        self.tab[thread_id].textBrowser.clear()
    #重新加载图片模板
    def click_reset(self,thread_id):
        textBrowser=self.tab[thread_id].textBrowser
        if any(self.isRunning):
            textBrowser.append('请先停止所有脚本再重置图片')
            return
        try:
            images=action.load_imgs(self.template_worker.game_name)
        except Exception as e:
            textBrowser.append(f'图片加载失败：{e}')
            return
        if not images:
            textBrowser.append('图片加载失败：未找到图片')
            return
        self.template_worker.imgs=images
        for worker in self.workers:
            if worker is not None:
                worker.imgs=images
        textBrowser.append(f'已重新加载图片：{len(images)}张')
    #更新日志按键
    def update_text_browser(self,text,thread_id):
        self.tab[thread_id].textBrowser.append(text)
    #连接/断开按键
    def click_restart(self,thread_id):
        if self.isRunning[thread_id]:
            textBrowser=self.tab[thread_id].textBrowser
            textBrowser.append('脚本运行中，请先停止')
            return
        mutex.lock()  # Acquire the lock
        if action.devices_tab[thread_id] is None:
            action.startup(self)
        else:
            action.reset_resolution(self)
        mutex.unlock()  # Release the lock
    #选择脚本同时设置默认次数
    def click_list(self,thread_id):
        lineEdit=self.tab[thread_id].lineEdit
        listWidget=self.tab[thread_id].listWidget
        #current list index
        index=listWidget.currentRow()
        #Get function list from dummy worker (already created)
        if self.workers[thread_id] is None:
            dummy = game.Worker(thread_id)
            default_count = str(dummy.func[index]['count_default'])
        else:
            default_count = str(self.workers[thread_id].func[index]['count_default'])
        #设置默认次数
        lineEdit.setText(default_count)
    #自动显示最新日志
    def text_changed(self,thread_id):
        #current tab
        textBrowser=self.tab[thread_id].textBrowser
        #scroll to bottom
        scrollbar=textBrowser.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    def stop_task(self, thread_id):
        tab = self.tab[thread_id]
        tab.pushButton_start.setText('开始')
        tab.pushButton_start.setEnabled(True)
        tab.pushButton_restart.setEnabled(True)
        if self.workers[thread_id] is not None:
            self.workers[thread_id].isRunning = False
        self.isRunning[thread_id] = False

    def read_run_count(self, thread_id):
        tab = self.tab[thread_id]
        text = tab.lineEdit.text()
        if text == 'inf':
            return float('inf')
        try:
            count = int(text)
        except ValueError:
            tab.textBrowser.append('请输入数字')
            tab.pushButton_start.setText('开始')
            return None
        if not 1 <= count <= 9999:
            tab.textBrowser.append('数字超出范围（1-9999）')
            tab.pushButton_start.setText('开始')
            return None
        return count

    def ensure_worker(self, thread_id):
        if self.workers[thread_id] is None:
            self.workers[thread_id] = game.Worker(thread_id)
            self.workers[thread_id].moveToThread(self.threads[thread_id])
            self.workers[thread_id].start_task.connect(
                self.workers[thread_id].execute_task,
                Qt.ConnectionType.QueuedConnection,
            )
            self.workers[thread_id].finished.connect(partial(self.thread_finished, thread_id=thread_id))
            self.workers[thread_id].progress.connect(self.update_text_browser)

    #开始/停止按键
    def start_stop(self, thread_id):
        tab = self.tab[thread_id]
        list_widget = tab.listWidget
        if self.threads[thread_id] and self.isRunning[thread_id]:
            self.stop_task(thread_id)
            return
        if not list_widget.selectedItems():
            tab.textBrowser.append('无效选项')
            return

        tab.textBrowser.append(list_widget.currentItem().text())
        index = list_widget.currentRow()
        run_count = self.read_run_count(thread_id)
        if run_count is None:
            return
        if index == 0:
            self.screen_show(thread_id)
            return

        self.ensure_worker(thread_id)
        self.t_start[thread_id] = time.time()
        self.isRunning[thread_id] = True
        self.workers[thread_id].isRunning = True
        tab.pushButton_start.setText('停止')
        tab.pushButton_restart.setEnabled(False)
        self.workers[thread_id].start_task.emit(index, run_count)
    def thread_finished(self,thread_id):
        tab = self.tab[thread_id]
        textBrowser = tab.textBrowser
        pushButton_start = tab.pushButton_start
        pushButton_restart = tab.pushButton_restart
        try:
            # Thread stays alive - just update UI (don't quit or delete)
            if self.workers[thread_id] is not None:
                self.workers[thread_id].isRunning = False
            self.isRunning[thread_id] = False

            #计时
            t_end = time.time()
            if self.t_start[thread_id]:
                hours, rem = divmod(t_end-self.t_start[thread_id], 3600)
                minutes, seconds = divmod(rem, 60)
                textBrowser.append('运行时间：{:0>2}:{:0>2}:{:0>2}'.format(int(hours),int(minutes),int(seconds)))
            textBrowser.append(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            textBrowser.append('脚本已结束！')
            if action.devices_tab[thread_id] is None:
                self.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
                pushButton_restart.setText('连接ADB')
            action.alarm(1)
        except Exception as error:
            textBrowser.append(f'更新结束状态失败：{error}')
        finally:
            pushButton_start.setText('开始')
            pushButton_start.setEnabled(True)
            pushButton_restart.setEnabled(True)
            self.isRunning[thread_id] = False
            if self.workers[thread_id] is not None:
                self.workers[thread_id].isRunning = False
    
    #屏幕截图和保存
    def screen_show(self,thread_id):
        from PyQt6.QtGui import QPixmap, QImage
        textBrowser=self.tab[thread_id].textBrowser
        #截屏
        try:
            screen=action.screenshot(thread_id)
        except action.AdbDeviceDisconnected as error:
            textBrowser.append(str(error))
            self.tabWidget.setTabText(thread_id, f'设备{thread_id+1}：桌面版')
            self.tab[thread_id].pushButton_restart.setText('连接ADB')
            return
        if isinstance(screen, int) and screen == -1:
            textBrowser.append('截图失败')
            return
        textBrowser.append(f'截图分辨率: {screen.shape[1]}x{screen.shape[0]}')
        screen = screen[0:screen.shape[0], 0:screen.shape[1]]
        h, w, ch = screen.shape
        bytesPerLine = ch * w
        image = QImage(screen.data, w, h, bytesPerLine, QImage.Format.Format_RGB888)
        #save image
        if image.save('screenshot.png'):
            textBrowser.append('已保存截图到 screenshot.png')
        else:
            textBrowser.append('保存截图失败')

        # Create a popup window to display the screenshot
        popup = QDialog()
        popup.setWindowTitle('屏幕截图')
        popup_label = QLabel()
        popup_label.setPixmap(QPixmap.fromImage(image))
        popup_layout = QVBoxLayout()
        popup_layout.addWidget(popup_label)
        popup.setLayout(popup_layout)
        popup.adjustSize()
        popup.exec()
        
####################################################
def load_saved_adb_ports(config_path):
    config = configparser.ConfigParser()
    config.read(config_path)
    ports = config.get('adb', 'ports', fallback='').split(',')
    legacy_port = config.get('adb', 'port', fallback='')
    if legacy_port:
        ports.append(legacy_port)
    return list(dict.fromkeys(port.strip() for port in ports if port.strip()))


def save_adb_port(config_path, port):
    config = configparser.ConfigParser()
    config.read(config_path)
    if not config.has_section('adb'):
        config.add_section('adb')
    ports = load_saved_adb_ports(config_path)
    if port not in ports:
        ports.append(port)
    config.set('adb', 'ports', ','.join(ports))
    config.remove_option('adb', 'port')
    os.makedirs(os.path.dirname(os.path.abspath(config_path)), exist_ok=True)
    with open(config_path, 'w', encoding='utf-8') as config_file:
        config.write(config_file)


def delete_saved_adb_port(config_path, port):
    config = configparser.ConfigParser()
    config.read(config_path)
    if not config.has_section('adb'):
        return
    ports = [saved_port for saved_port in load_saved_adb_ports(config_path) if saved_port != port]
    legacy_port = config.get('adb', 'port', fallback='')
    if ports:
        config.set('adb', 'ports', ','.join(ports))
    else:
        config.remove_option('adb', 'ports')
    if legacy_port == port:
        config.remove_option('adb', 'port')
    with open(config_path, 'w', encoding='utf-8') as config_file:
        config.write(config_file)


GENERAL_DEFAULTS = {
    'Nthread': '3',
    'game': 'yys',
    'debug': 'False',
}


def read_config(config_path):
    config = configparser.ConfigParser(inline_comment_prefixes=';')
    if config_path:
        config.read(config_path, encoding='utf-8')
    return config


def apply_general_defaults(config):
    if not config.has_section('general'):
        config.add_section('general')

    changed = False
    for option, default in GENERAL_DEFAULTS.items():
        if not config.get('general', option, fallback='').strip():
            config.set('general', option, default)
            changed = True
    return changed


def write_config(config, config_path):
    os.makedirs(os.path.dirname(os.path.abspath(config_path)), exist_ok=True)
    with open(config_path, 'w', encoding='utf-8') as config_file:
        config.write(config_file)


def find_config_path():
    script_dir = os.path.abspath(os.path.dirname(__file__))
    writable_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else script_dir
    writable_path = os.path.join(writable_dir, 'config.ini')
    candidates = [os.path.join(os.getcwd(), 'config.ini'), writable_path]
    if getattr(sys, 'frozen', False):
        candidates.append(resource_path('config.ini'))

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            if getattr(sys, 'frozen', False) and os.path.abspath(candidate) != os.path.abspath(writable_path):
                try:
                    if not os.path.isfile(writable_path):
                        shutil.copy2(candidate, writable_path)
                    candidate = writable_path
                except OSError:
                    pass
            return candidate
    return writable_path


def load_config():
    config_path = find_config_path()
    exists = os.path.isfile(config_path)
    config = read_config(config_path if exists else None)
    changed = apply_general_defaults(config)
    if not exists or changed:
        write_config(config, config_path)
    return config, config_path


def parse_args():
    parser = argparse.ArgumentParser(description='Input parameters')
    parser.add_argument('-game', '--game', help='游戏名称')
    parser.add_argument('-debug', '--debug', type=int, help='Debug模式')
    parser.add_argument('--gui-test', action='store_true', help='Show a simple GUI test message box and exit')
    return parser.parse_args()


def ensure_standard_streams():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8')
    if sys.stderr is None:
        log_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
        sys.stderr = open(os.path.join(log_dir, 'error.log'), 'a', encoding='utf-8')


def load_game(game_name):
    print(f'加载游戏脚本文件: {game_name}')
    game_path_candidate = resource_path(game_name)
    if os.path.isdir(game_path_candidate):
        sys.path.insert(0, game_path_candidate)
    else:
        sys.path.insert(0, os.path.join(os.path.abspath(os.path.dirname(__file__)), game_name))

    try:
        return importlib.import_module(game_name)
    except Exception as error:
        import traceback
        log_path = resource_path('error.log') if getattr(sys, 'frozen', False) else os.path.join(os.path.abspath(os.path.dirname(__file__)), 'error.log')
        try:
            with open(log_path, 'w', encoding='utf-8') as log_file:
                log_file.write('Failed to import game module:\n')
                log_file.write(traceback.format_exc())
        except OSError:
            pass
        print('Error importing game module:', error)
        print('Traceback written to', log_path)
        sys.exit(1)


def main():
    ensure_standard_streams()
    config, config_path = load_config()
    args = parse_args()

    try:
        debug_enabled = config.getboolean('general', 'debug')
    except (configparser.NoOptionError, configparser.NoSectionError, ValueError):
        debug_enabled = False
    if args.debug is not None:
        debug_enabled = args.debug == 1
    if debug_enabled:
        import faulthandler
        faulthandler.enable()

    global game_name
    game_name = args.game or config.get('general', 'game', fallback='yys')
    global game
    game = load_game(game_name)

    try:
        nthread = config.getint('general', 'Nthread')
    except (configparser.NoOptionError, configparser.NoSectionError, ValueError):
        nthread = 3
    if not 1 <= nthread <= 9999:
        nthread = 3
        print('Nthread 超出范围，使用默认值 3')
    print('线程总数量：', nthread)

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path('icon.png')))
    if args.gui_test:
        message_box = QMessageBox(QMessageBox.Icon.Information, 'GUI Test', 'GUI is working (test).')
        message_box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        message_box.open()
        QTimer.singleShot(500, app.quit)
        sys.exit(app.exec())

    window = MainWindow(
        nthread,
        saved_adb_ports=load_saved_adb_ports(config_path),
        adb_config_path=config_path,
    )
    window.show()
    print(f'操作系统: {sys.platform}')
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
