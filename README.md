感谢anywheretogo大佬提供的脚本框架，此脚本在原作基础上加入了很多功能，也修复了一些问题。开发测试均基于体验服，平台为电脑桌面版和安卓（支持模拟器和实体机多开）。本人体验服玩家，所以活动会根据体服尽快更新。脚本利用模块化设计，可以支持不同游戏运行。只需要在`config.ini`改变`game`的名字，同时创建同名文件夹即可。比如逆水寒的脚本正在开发中。
# 0. 脚本截图
支持全GUI界面运行，双线程单独运行两个客户端/模拟器。
<img width="804" alt="image" src="https://github.com/user-attachments/assets/db2da070-794d-4dad-ac0e-fdc9c5f71196">

# 1. 安装python
此脚本兼容Windows/macOS系统，并支持ADB使用模拟器，对于不了解python的用户，首先要安装python官方的必要安装包。下载地址: [Python 3.12.4](https://www.python.org/downloads/release/python-3124/)， 选择对应的系统安装文件。

# 2. 配置程序环境
安装好python后还需要另外安装4个python库，分别是opencv-python，pyautogui，mss，pyqt6。这个步骤Windows和macOS略有不同：<br/>
Windows/Linux：打开命令行（cmd）或者powershell运行：`pip install -r requirements.txt`<br/>
macOS：在终端（terminal）下运行：`pip3 install -r requirements.txt`

# 3. 配置 `config.ini`
脚本会读取运行目录中的 `config.ini`。源码运行时通常位于仓库根目录；打包运行时，程序先查找当前工作目录中的配置，再查找可执行文件所在目录中的配置，必要时会把打包资源中的默认配置复制到可执行文件目录。

配置文件格式如下（选项名不区分大小写）：

```ini
[general]
Nthread = 3
debug = False
game = yys

[adb]
ports = 16448,16416,16417
```

- `[general]`
  - `Nthread`：脚本界面中的设备/线程数量。必须是大于等于 1 的整数；未填写或无效时会使用默认值 `3`。
  - `debug`：是否启用详细调试日志。可使用 `True` 或 `False`；未填写时默认为 `False`。
  - `game`：要加载的游戏模块目录名。内置示例为 `yys`（阴阳师），逆水寒模块目录为 `nsh`。修改后需要在仓库根目录或可执行文件资源中存在与该名称相同的目录。
- `[adb]`
  - `ports`：已保存的 ADB 端口，多个端口用英文逗号分隔，例如 `16448,16416,16417`。该项可以省略。

`config.ini` 可以省略某些设置；缺少的 `[general]` 设置会使用默认值，并会在配置文件中补全。成功手动连接一个 ADB 端口后，脚本会把该端口保存到此处；删除已保存设备时，对应端口也会从配置中移除。

例如，运行两个线程、启用调试并加载阴阳师模块：

```ini
[general]
Nthread = 2
debug = True
game = yys

[adb]
ports = 16448,16416
```

# 4. 运行脚本
Windows系统双击运行`start.vbs`即可在不显示命令行窗口的情况下启动；运行逆水寒脚本则双击`start_nsh.vbs`。这需要已安装Python并且`pythonw.exe`在系统PATH中。需要查看终端输出以排查问题时，可以改用`start.bat`或`start_nsh.bat`。macOS/Linux需要在终端运行`./start.sh`。推荐使用雷电模拟器因为会自动设置ADB地址，MuMu模拟器会相对麻烦一些需要手动输入ADB端口。手动输入并成功连接的端口会保存到`config.ini`，下次会显示在已保存设备列表中。<br/>
桌面版必须使用管理员身份运行和原始分辨率即1136x640（安卓/模拟器会自动设置成桌面版分辨率），其它分辨率则需要重新截图才能正常工作。另外桌面版（非模拟器）游戏窗口务必要移动到左上角。<br/>

如果有任何问题请在讨论区发帖。解放双手 Have fun!

# 5. 游戏设置
关闭游戏里的“战斗结算个性化”选项，否则刷御魂副本会卡在结算界面：
<img width="596" alt="image" src="https://github.com/user-attachments/assets/c0bc662c-682e-4200-8fed-6df0cff03666" />

