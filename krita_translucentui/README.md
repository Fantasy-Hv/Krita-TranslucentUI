# Krita-TranslucentUI

Krita 的透明界面与 Matugen 动态配色插件。

- Python 插件包：`krita_translucentui`，入口描述文件：`krita_translucentui.desktop`（版本库中的源文件位于 `metadata/`）。
- 主题名称：`Krita-TranslucentUI`。
- 配色模板：`~/.config/matugen/templates/Krita-TranslucentUI.mat`。
- 生成配色：Linux 默认位于 `~/.local/share/krita/color-schemes/Krita-TranslucentUI.colors`；Windows 位于 `%APPDATA%/krita/color-schemes/Krita-TranslucentUI.colors`。设置了 `XDG_DATA_HOME` 的 Linux 系统使用该目录替代 `~/.local/share`。
- 模板设置分组：`[Krita-TranslucentUI]`。
- Matugen 模板标识：`[templates.krita_translucentui]`。
- 插件持久设置分组：`[KritaTranslucentUI]`。

在 Krita 的 Python 插件管理器中启用 **Krita-TranslucentUI**，重启后在“设置 → 主题”选择同名主题。修改模板并运行 Matugen 后会自动更新。操作说明见 `Manual.html`。
