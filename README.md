# Krita-TranslucentUI

为krita 设计的透明UI插件.

## 功能

- 通过配色文件配置UI颜色及不透明度
- 自动热重载配置
- 亚克力效果

![效果图](img/home.png)

![效果图](img/workspace.png)

![效果图](img/popup-menu.png)

![效果图](img/settings.png)

## 适用平台

Krita 5.3.x
Linux(支持内容和标题栏分别渲染的窗口合成器)

## 安装和使用

克隆仓库,或下载压缩包并解压.

如果你没有自定义krita资源目录,运行 install.sh

否则请手动将仓库根目录的krita_translucentui文件夹和krita_translucentui.desktop一起复制到krita的资源目录/pykrita中,再将config/Krita-TranslucentUI.colors 复制到资源目录/color-scheme中.

打开Krita

- 在顶部设置->主题中选择Krita-TranslucentUI
- 在顶部设置->配置krita->python插件管理中启用Krita-TranslucentUI

然后重启.

## 自定义

在顶部工具->脚本中可选择开启或关闭亚克力效果.

可以修改Krita-TranslucentUI.colors文件来自定义配色.

如果你使用matugen,可以使用config/matugen中的模板进行配置.



