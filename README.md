# ProtoBinEditor

一个基于 PyQt5 + Protobuf 的桌面端二进制编辑工具，专为游戏存档、配置等 Protobuf 二进制文件设计。支持延迟加载、字段实时编辑、主题切换、重复字段增删、合并更新、搜索定位等特性，帮助你轻松查看和修改 `.bin` 文件。

## ✨ 功能特性

- 🔧 **加载任意 `.proto` 文件**：通过 `protoc` 动态编译，自动识别所有消息类型。
- 📂 **打开与保存 `.bin` 文件**：选择消息类型后，将二进制数据反序列化为可编辑的树形结构。
- 🌳 **树形字段编辑**：支持所有 Protobuf 基本类型（int, float, bool, string, enum）及嵌套消息。
- ➕ **Repeated 字段增删**：右键菜单可直接添加、删除数组元素。
- 🔍 **搜索定位**：搜索字段名或值，支持展开/折叠全部，高效定位到目标字段。
- 🌗 **主题切换**：跟随系统、浅色、深色模式，适应不同工作环境。

## 📸 界面截图

> *（建议在此处放置应用主界面截图，展示树形编辑、搜索栏和主题效果）*

## 🛠 环境与依赖

- Python 3.7+
- [PyQt5](https://pypi.org/project/PyQt5/) (测试版本: 5.15.x)
- [protobuf](https://pypi.org/project/protobuf/) (≥3.12)
- **`protoc` 可执行文件** (Protocol Buffers 编译器)  
  下载地址：[https://github.com/protocolbuffers/protobuf/releases](https://github.com/protocolbuffers/protobuf/releases)
  
  安装后将 `protoc.exe` / `protoc` 所在目录加入 `PATH`，或在软件中手动指定路径。

## 🚀 快速开始

1. **安装 Python 依赖**
   ```bash
   pip install PyQt5 protobuf

2. **克隆仓库**
    ```base
    git clone https://github.com/imcloud/ProtoBinEditor.git
    cd ProtoBinEditor
    ```

3. **运行应用**
    ```bash
    python proto_bin_editor.py
    ```

4. **使用步骤**
    - 点击 "设置 protoc 路径" 选择 protoc 可执行文件。
    - 点击 "加载 .proto 文件" 选择一个 .proto 文件（会自动编译同目录下所有 .proto）。
    - 从下拉框中选择要编辑的 消息类型。
    - 点击 "加载 .bin 文件" 打开对应的二进制存档。
    - 在树形视图中直接编辑字段值。
    - 对于重复字段（数组），右键选择 "添加元素" 或 "删除此项"。
    - 完成后点击 "保存为 .bin" 导出。

## 💡 典型应用场景

### 1. 修改游戏存档

### 2. 版本更新后迁移存档

## 🧩 打包为可执行文件

若需在未安装 Python 的环境中使用，可用 PyInstaller 打包：

    pip install pyinstaller
    pyinstaller --noconfirm --windowed --onefile ^
      --icon=f.ico ^
      --add-data "f.ico;." ^
      --exclude-module tkinter ^
      --exclude-module test ^
      proto_bin_editor.py

生成的可执行文件位于 `dist` 目录。  


## 📁 项目结构

    ProtoBinEditor/
    ├── proto_bin_editor.py   # 主程序
    ├── f.ico                 # 应用程序图标
    ├── README.md             # 本文件
    ├── dist/                 # 生成的可执行文件存放目录
    └── include/              # 依赖

## ❓ 常见问题

**Q: 加载 `.proto` 时报错“protoc 编译失败”？**  
A: 确保 `protoc` 版本与 `protobuf` Python 包兼容，且同目录下所有依赖的 `.proto` 文件都存在。

**Q: 搜索结果很少？**  
A: 默认只搜索已展开的字段。谨慎点击 **"展开全部"** ，数据庞大时会卡很久。


## 🤝 贡献

欢迎提交 Issue 和 Pull Request！改进建议包括但不限于：
- 支持 `.json` 导入/导出
- 多标签页编辑
- 更多字段编辑交互优化

## 📄 许可证

[MIT License](LICENSE)

---

**Enjoy editing your protobuf bins! 🎮**

如果这个工具对你有帮助，请给个 ⭐ Star 支持一下~