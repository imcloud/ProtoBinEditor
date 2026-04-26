# proto_bin_editor.py
# 一个基于 PyQt5 + protobuf 的简单桌面应用原型（支持延迟加载 message 字段 + 字段值同步编辑）
# 添加了主题切换功能（跟随系统、浅色、深色模式）
# 新增：支持对 repeated 字段添加/删除元素

import sys
import os
import tempfile
import subprocess
import importlib.util
import json
from PyQt5.QtCore import QSettings, Qt, QTimer, QTranslator, QLocale, QLibraryInfo, QPoint
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon
from PyQt5.QtWidgets import (
    QApplication, QWidget, QPushButton, QVBoxLayout, QFileDialog,
    QLabel, QComboBox, QTreeWidget, QTreeWidgetItem,
    QLineEdit, QDoubleSpinBox, QCheckBox, QComboBox as QComboBoxWidget,
    QSpinBox, QScrollArea, QMessageBox, QStyleFactory, QHBoxLayout,
    QSizePolicy, QMenu, QAction
)
from google.protobuf import json_format, message as pb_message

version = "2.0.0"

# 获取系统缩放比例（适用于高 DPI 屏幕）
def get_system_scale_factor():
    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)
    
    # 获取屏幕的物理 DPI 和逻辑 DPI
    screen = app.primaryScreen()
    physical_dpi = screen.physicalDotsPerInch()
    logical_dpi = screen.logicalDotsPerInch()
    
    # 计算缩放比例（以 96 DPI 为基准）
    base_dpi = 96.0
    scale_factor = max(1.0, round(physical_dpi / base_dpi, 1))
    
    # 在 Windows 上使用更精确的缩放计算
    # if sys.platform == "win32":
    #     try:
    #         import ctypes
    #         # 获取 Windows 的缩放设置
    #         ctypes.windll.shcore.SetProcessDpiAwareness(1)
    #         scale_factor = ctypes.windll.shcore.GetScaleFactorForDevice(0) / 100.0
    #     except:
    #         pass
    
    # 确保缩放比例在合理范围内
    return max(1.0, min(scale_factor, 3.0))

def resource_path(relative_path):
    """用于 PyInstaller 中正确加载资源文件"""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.abspath(relative_path)

class ProtoBinEditor(QWidget):
    def __init__(self):
        super().__init__()
        # 窗口显示前设置图标
        self.setWindowIcon(QIcon(resource_path("f.ico")))
        # 获取系统缩放比例
        self.scale_factor = get_system_scale_factor()
        print(f"检测到系统缩放比例: {self.scale_factor * 100}%")
        
        # 设置窗口标题和初始大小（基于缩放比例调整）
        self.setWindowTitle(f"Protobuf Bin 编辑器 by 决定吃小菜")
        base_width, base_height = 960, 720
        self.resize(
            int(base_width * self.scale_factor), 
            int(base_height * self.scale_factor)
        )
        
        # 设置应用字体（基于缩放比例调整大小）
        app_font = QApplication.font()
        app_font.setPointSize(int(app_font.pointSize() * self.scale_factor))
        QApplication.setFont(app_font)
        
        # 初始化变量
        self.proto_file = None
        self.message_type = None
        self.descriptor_path = None
        self.message_module = None
        self.binary_data = None
        self.message_instance = None
        self.protoc_path = None
        self.editor_map = {}
        
        # 创建 QSettings 对象用于持久化设置
        self.settings = QSettings("ProtoBinEditor", "Config")
        
        # 创建主布局
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(
            int(10 * self.scale_factor), 
            int(10 * self.scale_factor), 
            int(10 * self.scale_factor), 
            int(10 * self.scale_factor)
        )
        main_layout.setSpacing(int(8 * self.scale_factor))
        
        # 创建顶部状态栏+主题按钮布局
        top_bar_layout = QHBoxLayout()
        top_bar_layout.setContentsMargins(0, 0, 0, int(10 * self.scale_factor))
        top_bar_layout.setSpacing(int(10 * self.scale_factor))

        # 主题选择
        self.theme_label = QLabel("主题:")
        self.theme_label.setStyleSheet(f"font-size: {int(12 * self.scale_factor)}pt;")
        top_bar_layout.addWidget(self.theme_label)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["跟随系统", "浅色模式", "深色模式"])
        self.theme_combo.setMinimumHeight(int(30 * self.scale_factor))
        self.theme_combo.setStyleSheet(f"font-size: {int(12 * self.scale_factor)}pt;")
        self.theme_combo.currentIndexChanged.connect(self.change_theme)
        top_bar_layout.addWidget(self.theme_combo)

        # 横向拉伸空白（让 status_bar 占剩余空间）
        top_bar_layout.addStretch()

        # 状态栏
        self.status_bar = QLabel("就绪")
        self.status_bar.setStyleSheet(f"""
            QLabel {{
                background-color: #f0f0f0;
                border-top: 1px solid #a0a0a0;
                padding: {int(6 * self.scale_factor)}px;
                font-size: {int(24 * self.scale_factor)}pt;
            }}
        """)
        self.status_bar.setMinimumHeight(int(30 * self.scale_factor))
        self.status_bar.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
        self.status_bar.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top_bar_layout.addWidget(self.status_bar, stretch=1)
        main_layout.addLayout(top_bar_layout)
        
        # 创建内容布局
        content_layout = QVBoxLayout()
        content_layout.setSpacing(int(12 * self.scale_factor))
        main_layout.addLayout(content_layout)
        
        # 设置主布局
        self.setLayout(main_layout)
        
        # 创建 UI 组件（使用缩放后的尺寸）
        self.btn_set_protoc = QPushButton("设置 protoc 路径")
        self.btn_set_protoc.setMinimumHeight(int(35 * self.scale_factor))
        self.btn_set_protoc.setToolTip("选择 protoc.exe 可执行文件路径，用于编译 .proto 文件")
        self.btn_set_protoc.clicked.connect(self.set_protoc_path)
        content_layout.addWidget(self.btn_set_protoc)
        
        # 显示当前 protoc 路径
        self.lbl_current_protoc = QLabel("当前 protoc 路径: 未设置")
        self.lbl_current_protoc.setStyleSheet(f"font-size: {int(10 * self.scale_factor)}pt;")
        self.lbl_current_protoc.setTextInteractionFlags(Qt.TextSelectableByMouse)
        content_layout.addWidget(self.lbl_current_protoc)

        self.btn_load_proto = QPushButton("加载 .proto 文件")
        self.btn_load_proto.setMinimumHeight(int(35 * self.scale_factor))
        self.btn_load_proto.setToolTip("选择管理二进制数据的 .proto 文件")
        self.btn_load_proto.clicked.connect(self.load_proto)
        content_layout.addWidget(self.btn_load_proto)

        self.btn_load_bin = QPushButton("加载 .bin 文件")
        self.btn_load_bin.setMinimumHeight(int(35 * self.scale_factor))
        self.btn_load_bin.setToolTip("选择要加载的protobuf二进制文件，必须与proto文件对应")
        self.btn_load_bin.clicked.connect(self.load_bin)
        self.btn_load_bin.setEnabled(False)
        content_layout.addWidget(self.btn_load_bin)

        self.message_label = QLabel("选择消息类型：")
        self.message_label.setStyleSheet(f"font-size: {int(10 * self.scale_factor)}pt;")
        content_layout.addWidget(self.message_label)
        
        self.message_combo = QComboBox()
        self.message_combo.setMinimumHeight(int(30 * self.scale_factor))
        self.message_combo.setStyleSheet(f"font-size: {int(10 * self.scale_factor)}pt;")
        content_layout.addWidget(self.message_combo)

        # 搜索栏布局
        search_layout = QHBoxLayout()
        # 左侧：展开/折叠按钮
        self.btn_expand_all = QPushButton("展开全部")
        self.btn_expand_all.setToolTip("展开所有节点以搜索全部字段（可能较慢）")
        self.btn_expand_all.clicked.connect(self.expand_all)
        self.btn_collapse_all = QPushButton("折叠全部")
        self.btn_collapse_all.setToolTip("折叠所有节点")
        self.btn_collapse_all.clicked.connect(self.collapse_all)
        search_layout.addWidget(self.btn_expand_all)
        search_layout.addWidget(self.btn_collapse_all)
        search_layout.addSpacing(int(10 * self.scale_factor))

        # 中间：搜索输入框（弹性空间）
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("在展开项中搜索字段名或值…")
        self.search_input.setMinimumHeight(int(30 * self.scale_factor))
        self.search_input.returnPressed.connect(self.search_next)  # 回车搜索下一个
        search_layout.addWidget(self.search_input, 1)  # 拉伸因子=1，占据剩余空间

        # 右侧：上一个/下一个按钮
        self.btn_search_prev = QPushButton("↑上一个")
        self.btn_search_prev.setToolTip("上一个匹配项")
        self.btn_search_prev.clicked.connect(self.search_prev)
        self.btn_search_next = QPushButton("下一个↓")
        self.btn_search_next.setToolTip("下一个匹配项")
        self.btn_search_next.clicked.connect(self.search_next)
        search_layout.addWidget(self.btn_search_prev)
        search_layout.addWidget(self.btn_search_next)
        # 插入到布局
        content_layout.addLayout(search_layout)
        # 初始化缓存
        self._all_items_cache = None

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["字段", "值"])
        self.tree.setStyleSheet(f"""
            QTreeWidget {{
                font-size: {int(10 * self.scale_factor)}pt;
            }}
            QTreeWidget::item {{
                height: {int(28 * self.scale_factor)}px;
            }}
        """)
        self.tree.header().setDefaultSectionSize(int(300 * self.scale_factor))
        self.tree.header().setMinimumHeight(int(30 * self.scale_factor))
        self.tree.setIndentation(int(20 * self.scale_factor))
        self.tree.itemExpanded.connect(self.lazy_expand)
        
        # 启用右键菜单
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_context_menu)
        
        content_layout.addWidget(self.tree)

        self.btn_save_bin = QPushButton("保存为 .bin")
        self.btn_save_bin.setMinimumHeight(int(35 * self.scale_factor))
        self.btn_save_bin.clicked.connect(self.save_bin)
        self.btn_save_bin.setEnabled(False)
        save_layout = QHBoxLayout()
        save_layout.setContentsMargins(int(160 * self.scale_factor), 0, int(160 * self.scale_factor), 0)
        save_layout.addWidget(self.btn_save_bin)
        content_layout.addLayout(save_layout)

        # 尝试从设置中加载上次保存的 protoc 路径
        saved_protoc = self.settings.value("protoc_path")
        if saved_protoc and os.path.exists(saved_protoc):
            self.protoc_path = saved_protoc
            self.lbl_current_protoc.setText(f"当前 protoc 路径: {self.protoc_path}")
            self.update_status(f"已加载上次保存的 protoc 路径: {self.protoc_path}")
            # 启用加载 .proto 文件的按钮
            self.btn_load_proto.setEnabled(True)
        else:
            self.update_status("请先设置 protoc 路径")
            # 禁用加载 .proto 文件的按钮
            self.btn_load_proto.setEnabled(False)
            
        # 加载保存的主题设置
        saved_theme = self.settings.value("theme", "跟随系统")
        index = self.theme_combo.findText(saved_theme)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        else:
            self.theme_combo.setCurrentIndex(0)  # 默认跟随系统
            
        # 初始应用主题
        self.apply_theme(saved_theme)
        
        # 监听系统主题变化（仅当选择"跟随系统"时有效）
        self.dark_mode_query = None
        if hasattr(Qt, 'AA_EnableHighDpiScaling'):
            QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        
        # 设置定时器检查系统主题变化
        self.theme_check_timer = QTimer(self)
        self.theme_check_timer.timeout.connect(self.check_system_theme)
        self.theme_check_timer.start(5000)  # 每5秒检查一次

        # 添加右下角版本信息
        version_layout = QHBoxLayout()
        version_layout.setContentsMargins(int(10 * self.scale_factor), 0, int(10 * self.scale_factor), int(4 * self.scale_factor))
        version_layout.addStretch()  # 左边撑开
        self.version_label = QLabel(f"当前版本：{version}")
        self.version_label.setStyleSheet(f"font-size: {int(10 * self.scale_factor)}pt; color: gray;")
        version_layout.addWidget(self.version_label)
        main_layout.addLayout(version_layout)

    # ========== 右键菜单功能 ==========
    def show_context_menu(self, pos: QPoint):
        """显示右键菜单"""
        item = self.tree.itemAt(pos)
        if not item:
            return
        
        # 获取 item 存储的数据
        data = item.data(0, 1000)
        if not data:
            return
        
        menu = QMenu(self)
        
        # 判断是否为 repeated 字段的父节点（显示 "[n items]"）
        if isinstance(data, tuple) and len(data) == 3:
            field, value, msg = data
            if field.label == field.LABEL_REPEATED:
                # 可以添加新元素
                add_action = QAction("添加元素", self)
                add_action.triggered.connect(lambda: self.add_repeated_item(item, field, value, msg))
                menu.addAction(add_action)
        elif isinstance(data, tuple) and len(data) == 4:
            # 这是 repeated 字段中某个消息类型的子项 (field, elem, list_obj, index)
            field, elem, list_obj, index = data
            # 可以删除该元素
            del_action = QAction("删除此项", self)
            del_action.triggered.connect(lambda: self.delete_repeated_item(item, field, list_obj, index))
            menu.addAction(del_action)
            # 如果是消息类型，也可以在此处添加新元素（但通常在父节点添加）
        else:
            # 检查 editor_map 中是否有对应的项（基本类型子项）
            if id(item) in self.editor_map:
                field, context, editor = self.editor_map[id(item)]
                if isinstance(context, tuple):  # 说明是 repeated 中的基本类型元素
                    list_obj, index = context
                    del_action = QAction("删除此项", self)
                    del_action.triggered.connect(lambda: self.delete_repeated_item(item, field, list_obj, index))
                    menu.addAction(del_action)
        
        if not menu.isEmpty():
            menu.exec_(self.tree.viewport().mapToGlobal(pos))

    def add_repeated_item(self, parent_item, field, list_obj, msg):
        """向 repeated 字段添加新元素"""
        try:
            if field.type == field.TYPE_MESSAGE:
                # 获取消息类并创建新实例
                msg_cls = list_obj.add()
            else:
                # 基本类型，根据类型添加默认值
                default_val = self._get_default_value_for_field(field)
                list_obj.append(default_val)
            
            # 刷新父节点下的子项（重新填充）
            self._refresh_repeated_children(parent_item, field, list_obj, msg)
            self.update_status(f"已向字段 '{field.name}' 添加新元素")
        except Exception as e:
            QMessageBox.critical(self, "添加失败", f"添加元素时出错: {str(e)}")

    def delete_repeated_item(self, item, field, list_obj, index):
        """从 repeated 字段删除指定索引的元素"""
        try:
            # 从列表中删除
            del list_obj[index]
            
            # 获取父节点（可能是 repeated 字段节点，也可能是其子节点）
            parent = item.parent()
            if parent is None:
                # 如果 item 本身就是 repeated 字段节点？不应该发生
                return
            # 刷新父节点下的子项
            parent_data = parent.data(0, 1000)
            if parent_data and len(parent_data) == 3:
                p_field, p_list, p_msg = parent_data
                self._refresh_repeated_children(parent, p_field, p_list, p_msg)
            self.update_status(f"已删除字段 '{field.name}' 的第 {index} 个元素")
        except Exception as e:
            QMessageBox.critical(self, "删除失败", f"删除元素时出错: {str(e)}")

    def _get_default_value_for_field(self, field):
        """根据字段类型返回默认值"""
        ft = field.type
        if ft in (field.TYPE_INT32, field.TYPE_INT64, field.TYPE_UINT32, field.TYPE_UINT64,
                  field.TYPE_SINT32, field.TYPE_SINT64, field.TYPE_FIXED32, field.TYPE_FIXED64,
                  field.TYPE_SFIXED32, field.TYPE_SFIXED64):
            return 0
        elif ft == field.TYPE_FLOAT or ft == field.TYPE_DOUBLE:
            return 0.0
        elif ft == field.TYPE_BOOL:
            return False
        elif ft == field.TYPE_STRING or ft == field.TYPE_BYTES:
            return ""
        elif ft == field.TYPE_ENUM:
            # 返回枚举的第一个值
            enum_values = field.enum_type.values
            if enum_values:
                return enum_values[0].number
            return 0
        else:
            return ""

    def _refresh_repeated_children(self, parent_item, field, list_obj, msg):
        """刷新 repeated 字段的子项显示"""
        # 清空子项
        for i in reversed(range(parent_item.childCount())):
            child = parent_item.child(i)
            # 清理编辑器映射
            if id(child) in self.editor_map:
                del self.editor_map[id(child)]
            parent_item.removeChild(child)
        
        # 更新父节点显示文本
        parent_item.setText(1, f"[{len(list_obj)} items]")
        
        # 重新填充子项（延迟加载）
        parent_item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        # 如果当前是展开状态，则立即填充
        if parent_item.isExpanded():
            self.lazy_expand(parent_item)
        else:
            # 否则只标记有待加载数据
            pass

    # ========== 以下为原有方法（保持不变，仅列出关键修改处） ==========
    def update_status(self, message):
        """更新状态栏消息"""
        self.status_bar.setText(message)
        
    def change_theme(self):
        """更改应用主题"""
        theme = self.theme_combo.currentText()
        self.settings.setValue("theme", theme)
        self.apply_theme(theme)
        self.update_status(f"已切换到主题: {theme}")
        
    def apply_theme(self, theme_name):
        """应用指定的主题"""
        app = QApplication.instance()
        
        # 重置为默认调色板
        app.setPalette(QApplication.style().standardPalette())
        
        if theme_name == "深色模式":
            self.set_dark_theme()
        elif theme_name == "浅色模式":
            self.set_light_theme()
        else:  # 跟随系统
            self.follow_system_theme()
            
        # 更新UI样式
        self.update_ui_style()
        
    def set_light_theme(self):
        """设置浅色主题"""
        palette = QPalette()
        
        # 基础颜色 - 使用柔和的蓝灰色调
        base_color = QColor(240, 245, 250)  # 淡蓝灰背景
        text_color = QColor(30, 30, 40)      # 深灰蓝色文本
        highlight_color = QColor(65, 105, 225) # 皇家蓝高亮
        
        # 设置调色板
        palette.setColor(QPalette.Window, base_color)
        palette.setColor(QPalette.WindowText, text_color)
        palette.setColor(QPalette.Base, QColor(255, 255, 255))  # 纯白控件背景
        palette.setColor(QPalette.AlternateBase, QColor(235, 240, 245))  # 交替行背景
        palette.setColor(QPalette.ToolTipBase, QColor(255, 255, 240))  # 象牙色提示背景
        palette.setColor(QPalette.ToolTipText, text_color)
        palette.setColor(QPalette.Text, text_color)
        palette.setColor(QPalette.Button, QColor(230, 235, 245))  # 淡蓝灰按钮
        palette.setColor(QPalette.ButtonText, text_color)
        palette.setColor(QPalette.BrightText, Qt.red)
        palette.setColor(QPalette.Link, highlight_color)
        palette.setColor(QPalette.Highlight, highlight_color)
        palette.setColor(QPalette.HighlightedText, Qt.white)
        
        # 禁用状态颜色
        palette.setColor(QPalette.Disabled, QPalette.Text, QColor(170, 170, 180))
        palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(170, 170, 180))
        
        QApplication.setPalette(palette)
        
    def set_dark_theme(self):
        """设置深色主题"""
        palette = QPalette()
        
        # 基础颜色 - 使用深蓝灰色调
        base_color = QColor(25, 35, 45)      # 深蓝灰背景
        text_color = QColor(220, 230, 240)    # 淡蓝灰文本
        highlight_color = QColor(70, 130, 180) # 钢蓝色高亮
        
        # 设置调色板
        palette.setColor(QPalette.Window, base_color)
        palette.setColor(QPalette.WindowText, text_color)
        palette.setColor(QPalette.Base, QColor(40, 50, 60))  # 深灰蓝控件背景
        palette.setColor(QPalette.AlternateBase, QColor(35, 45, 55))  # 交替行背景
        palette.setColor(QPalette.ToolTipBase, QColor(50, 60, 70))
        palette.setColor(QPalette.ToolTipText, text_color)
        palette.setColor(QPalette.Text, text_color)
        palette.setColor(QPalette.Button, QColor(50, 60, 70))  # 深灰蓝按钮
        palette.setColor(QPalette.ButtonText, text_color)
        palette.setColor(QPalette.BrightText, Qt.red)
        palette.setColor(QPalette.Link, QColor(100, 150, 220))  # 亮蓝色链接
        palette.setColor(QPalette.Highlight, highlight_color)
        palette.setColor(QPalette.HighlightedText, Qt.white)
        
        # 禁用状态颜色
        palette.setColor(QPalette.Disabled, QPalette.Text, QColor(140, 150, 160))
        palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(140, 150, 160))
        
        QApplication.setPalette(palette)
        
    def follow_system_theme(self):
        """跟随系统主题"""
        # 检测系统是否处于深色模式
        is_dark = False
        
        # 方法1: 使用QPalette检测
        palette = QApplication.palette()
        text_color = palette.color(QPalette.WindowText)
        bg_color = palette.color(QPalette.Window)
        
        # 简单的亮度检测
        text_brightness = text_color.red() * 0.299 + text_color.green() * 0.587 + text_color.blue() * 0.114
        bg_brightness = bg_color.red() * 0.299 + bg_color.green() * 0.587 + bg_color.blue() * 0.114
        
        if bg_brightness < text_brightness:
            is_dark = True
            
        # 方法2: 特定平台的检测 (Windows)
        if sys.platform == "win32":
            try:
                import winreg
                registry = winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
                key = winreg.OpenKey(registry, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                winreg.CloseKey(key)
                is_dark = (value == 0)
            except:
                pass
        
        # 应用检测到的主题
        if is_dark:
            self.set_dark_theme()
        else:
            self.set_light_theme()
            
        self.update_status(f"已跟随系统主题: {'深色模式' if is_dark else '浅色模式'}")
        
    def check_system_theme(self):
        """检查系统主题是否变化（仅当选择"跟随系统"时）"""
        if self.theme_combo.currentText() == "跟随系统":
            self.follow_system_theme()
            
    def update_ui_style(self):
        """更新UI组件的样式"""
        # 更新状态栏样式
        palette = QApplication.palette()
        bg_color = palette.color(QPalette.Window)
        text_color = palette.color(QPalette.WindowText)
        border_color = palette.color(QPalette.Mid)
        
        # 计算状态栏背景色的对比色
        status_bg = bg_color.darker(110) if bg_color.lightness() > 128 else bg_color.lighter(110)
        
        self.status_bar.setStyleSheet(f"""
            QLabel {{
                background-color: {status_bg.name()};
                color: {text_color.name()};
                border-top: 1px solid {border_color.name()};
                padding: {int(5 * self.scale_factor)}px;
                font-size: {int(10 * self.scale_factor)}pt;
            }}
        """)
        
        # 更新树形视图样式
        self.tree.setStyleSheet(f"""
            QTreeWidget {{
                font-size: {int(10 * self.scale_factor)}pt;
                background-color: {palette.color(QPalette.Base).name()};
                color: {palette.color(QPalette.Text).name()};
                alternate-background-color: {palette.color(QPalette.AlternateBase).name()};
            }}
            QTreeWidget::item {{
                height: {int(28 * self.scale_factor)}px;
            }}
            QHeaderView::section {{
                background-color: {palette.color(QPalette.Button).name()};
                color: {palette.color(QPalette.ButtonText).name()};
                padding: {int(4 * self.scale_factor)}px;
                border: 1px solid {palette.color(QPalette.Mid).name()};
            }}
        """)
        
        # 更新按钮样式
        button_style = f"""
            QPushButton {{
                background-color: {palette.color(QPalette.Button).name()};
                color: {palette.color(QPalette.ButtonText).name()};
                border: 1px solid {palette.color(QPalette.Mid).name()};
                border-radius: {int(4 * self.scale_factor)}px;
                padding: {int(5 * self.scale_factor)}px {int(10 * self.scale_factor)}px;
                min-height: {int(35 * self.scale_factor)}px;
            }}
            QPushButton:hover {{
                background-color: {palette.color(QPalette.Button).lighter(110).name()};
            }}
            QPushButton:pressed {{
                background-color: {palette.color(QPalette.Button).darker(110).name()};
            }}
            QPushButton:disabled {{
                background-color: {palette.color(QPalette.Button).darker(150).name()};
                color: {palette.color(QPalette.ButtonText).darker(150).name()};
            }}
        """
        
        self.btn_set_protoc.setStyleSheet(button_style)
        self.btn_load_proto.setStyleSheet(button_style)
        self.btn_load_bin.setStyleSheet(button_style)
        self.btn_save_bin.setStyleSheet(button_style)
        
        # 更新标签样式
        label_style = f"""
            QLabel {{
                color: {palette.color(QPalette.WindowText).name()};
                font-size: {int(10 * self.scale_factor)}pt;
            }}
        """
        
        self.theme_label.setStyleSheet(label_style)
        self.lbl_current_protoc.setStyleSheet(label_style)
        self.message_label.setStyleSheet(label_style)
        
        # 更新下拉框样式
        combo_style = f"""
            QComboBox {{
                background-color: {palette.color(QPalette.Base).name()};
                color: {palette.color(QPalette.Text).name()};
                border: 1px solid {palette.color(QPalette.Mid).name()};
                border-radius: {int(4 * self.scale_factor)}px;
                padding: {int(2 * self.scale_factor)}px {int(10 * self.scale_factor)}px;
                min-height: {int(30 * self.scale_factor)}px;
            }}
            QComboBox::drop-down {{
                border: 0px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {palette.color(QPalette.Base).name()};
                color: {palette.color(QPalette.Text).name()};
                selection-background-color: {palette.color(QPalette.Highlight).name()};
                selection-color: {palette.color(QPalette.HighlightedText).name()};
            }}
        """
        
        self.theme_combo.setStyleSheet(combo_style)
        self.message_combo.setStyleSheet(combo_style)
        
    def set_protoc_path(self):
        """设置 protoc 路径并保存到设置"""
        path, _ = QFileDialog.getOpenFileName(
            self, 
            "选择 protoc 可执行文件", 
            "", 
            "Executable (*.exe);;All Files (*)"
        )
        
        if path:
            # 验证选择的文件是否有效
            if os.path.isfile(path) and os.access(path, os.X_OK):
                self.protoc_path = path
                self.lbl_current_protoc.setText(f"当前 protoc 路径: {self.protoc_path}")
                
                # 保存路径到设置
                self.settings.setValue("protoc_path", self.protoc_path)
                
                # 启用加载 proto 文件的按钮
                self.btn_load_proto.setEnabled(True)
                self.update_status(f"protoc 路径已设置: {self.protoc_path}")
                
                # 重置状态，需要重新加载 .proto 文件
                self.reset_state()
            else:
                QMessageBox.warning(
                    self, 
                    "无效文件", 
                    "选择的文件不是有效的可执行文件，请重新选择。"
                )
                self.update_status("选择无效，请重新设置 protoc 路径")

    def reset_state(self):
        """重置程序状态"""
        # 清除当前加载的 proto 模块
        self.message_module = None
        self.message_combo.clear()
        
        # 清除二进制数据
        self.binary_data = None
        self.message_instance = None
        
        # 清除树视图
        self.tree.clear()
        self.editor_map.clear()
        
        self.btn_load_proto.setText(f"加载 .proto 文件")
        self.btn_load_bin.setText(f"加载 .bin 文件")
        # 禁用相关按钮
        self.btn_load_bin.setEnabled(False)
        self.btn_save_bin.setEnabled(False)
        
        self.update_status("状态已重置，请重新加载 .proto 文件")

    def load_proto(self):
        """加载并编译 .proto 文件"""
        if not self.protoc_path:
            QMessageBox.warning(
                self, 
                "缺少 protoc 路径", 
                "请先设置 protoc 路径"
            )
            self.update_status("错误：未设置 protoc 路径")
            return
            
        path, _ = QFileDialog.getOpenFileName(
            self, 
            "选择 .proto 文件", 
            "", 
            "Proto Files (*.proto)"
        )
        
        if not path:
            self.update_status("已取消选择 .proto 文件")
            return

        self.proto_file = path
        self.tmp_dir = tempfile.mkdtemp()
        proto_dir = os.path.dirname(path)
        proto_files = [f for f in os.listdir(proto_dir) if f.endswith(".proto")]

        self.update_status("正在使用 protoc 编译 .proto 文件...")
        
        try:
            result = subprocess.run([
                self.protoc_path, 
                f"--proto_path={proto_dir}",
                f"--python_out={self.tmp_dir}", 
                *proto_files
            ], cwd=proto_dir, capture_output=True, text=True)
        except Exception as e:
            QMessageBox.critical(
                self,
                "protoc 执行错误",
                f"执行 protoc 时出错: {str(e)}"
            )
            self.update_status(f"protoc 执行错误: {str(e)}")
            return

        if result.returncode != 0:
            error_msg = f"protoc 编译失败: {result.stderr}"
            QMessageBox.critical(
                self,
                "protoc 编译失败",
                error_msg
            )
            self.update_status(error_msg)
            return

        py_name = os.path.splitext(os.path.basename(path))[0] + "_pb2"
        pb2_path = os.path.join(self.tmp_dir, py_name + ".py")
        
        if not os.path.exists(pb2_path):
            error_msg = f"编译失败: 未生成 {py_name}.py 文件"
            QMessageBox.critical(
                self,
                "编译失败",
                error_msg
            )
            self.update_status(error_msg)
            return

        spec = importlib.util.spec_from_file_location(py_name, pb2_path)

        if self.tmp_dir not in sys.path:
            sys.path.insert(0, self.tmp_dir)

        try:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        except Exception as e:
            error_msg = f"加载编译后的模块时出错: {str(e)}"
            QMessageBox.critical(
                self,
                "模块加载错误",
                error_msg
            )
            self.update_status(error_msg)
            return

        # 重置状态，需要重新加载 .proto 文件
        self.reset_state()
        self.message_module = module
        self.message_combo.clear()
        
        # 找出所有消息类型
        message_types = []
        for name in dir(module):
            obj = getattr(module, name)
            if hasattr(obj, "FromString") and not name.endswith('_pb2'):
                message_types.append(name)
        
        if not message_types:
            QMessageBox.warning(
                self,
                "未找到消息类型",
                "在编译后的模块中未找到任何消息类型"
            )
            self.update_status("警告：未找到消息类型")
            return
            
        self.message_combo.addItems(message_types)
        self.update_status(f"成功加载 .proto 文件，找到 {len(message_types)} 个消息类型")
        # 更新按钮名字
        filename = os.path.basename(path)
        self.btn_load_proto.setText(f"已加载 {filename} 文件")
        self.btn_load_bin.setText(f"加载 .bin 文件")
        # 启用加载 bin 文件的按钮
        self.btn_load_bin.setEnabled(True)

    def load_bin(self):
        """加载 .bin 文件并解析为 Protobuf 消息"""
        if not self.message_module:
            QMessageBox.warning(
                self,
                "未加载 .proto 文件",
                "请先加载 .proto 文件"
            )
            self.update_status("错误：未加载 .proto 文件")
            return
            
        path, _ = QFileDialog.getOpenFileName(
            self, 
            "选择 .bin 文件", 
            "", 
            "Binary Files (*.*)"
        )
        
        if not path:
            self.update_status("已取消选择 .bin 文件")
            return

        try:
            with open(path, "rb") as f:
                self.binary_data = f.read()
        except Exception as e:
            QMessageBox.critical(
                self,
                "文件读取错误",
                f"读取 .bin 文件时出错: {str(e)}"
            )
            self.update_status(f"文件读取错误: {str(e)}")
            return

        class_name = self.message_combo.currentText()
        if not class_name:
            QMessageBox.warning(
                self,
                "未选择消息类型",
                "请先在组合框中选择一个消息类型"
            )
            self.update_status("错误：未选择消息类型")
            return
            
        try:
            cls = getattr(self.message_module, class_name)
            self.message_instance = cls()
            self.message_instance.ParseFromString(self.binary_data)
        except Exception as e:
            QMessageBox.critical(
                self,
                "解析错误",
                f"解析 .bin 文件时出错: {str(e)}"
            )
            self.update_status(f"解析错误: {str(e)}")
            return

        # 更新按钮名字
        filename = os.path.basename(path)
        self.btn_load_bin.setText(f"已加载 {filename} 文件")

        self.tree.clear()
        self.editor_map.clear()
        self.populate_tree(self.tree.invisibleRootItem(), self.message_instance, depth=1)
        self.update_status(f"成功加载 .bin 文件，消息类型: {class_name}")
        self.btn_save_bin.setEnabled(True)

    def populate_tree(self, parent_item, msg, depth):
        """填充树形视图（显示所有字段，包括默认值）"""
        if not isinstance(msg, pb_message.Message):
            return

        for field in msg.DESCRIPTOR.fields:
            field_name = field.name
            value = getattr(msg, field_name)

            if field.label == field.LABEL_REPEATED:
                item = QTreeWidgetItem(parent_item, [field_name, f"[{len(value)} items]"])
                item.setData(0, 1000, (field, value, msg))
                item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
                if depth > 0:
                    self.lazy_expand(item, preload=True, depth=depth - 1)

            elif field.type == field.TYPE_MESSAGE:
                sub_msg = value
                item = QTreeWidgetItem(parent_item, [field_name, "(message)"])
                item.setData(0, 1000, (field, sub_msg, msg))
                item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
                if depth > 0:
                    self.lazy_expand(item, preload=True, depth=depth - 1)

            else:
                editor = self.create_editor(field, value, msg)
                item = QTreeWidgetItem(parent_item, [field_name])
                self.tree.setItemWidget(item, 1, editor)
                self.editor_map[id(item)] = (field, msg, editor)

    def lazy_expand(self, item, preload=False, depth=1):
        """延迟加载树形视图的子项"""
        if item.childCount() == 0 and item.data(0, 1000):
            data = item.data(0, 1000)
            
            # 处理不同类型的数据存储
            if len(data) == 4:  # (field, elem, value, index)
                field, elem, value, index = data
                # 处理重复字段中的消息元素
                self.populate_tree(item, elem, depth)
            elif len(data) == 3:  # (field, value, msg)
                field, value, msg = data
                item.takeChildren()
                
                if field.label == field.LABEL_REPEATED:
                    for i, elem in enumerate(value):
                        item_text = f"[{i}]"
                        if field.type == field.TYPE_MESSAGE:
                            # 检查是否有 'name' 字段且值非空
                            if 'name' in elem.DESCRIPTOR.fields_by_name:
                                name_val = getattr(elem, 'name', '')
                                if name_val:
                                    item_text = f"[{i}] {name_val}"
                        if field.type == field.TYPE_MESSAGE:
                            child = QTreeWidgetItem(item, [item_text, "(message)"])
                            child.setData(0, 1000, (field, elem, value, i))
                            child.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
                            if preload and depth > 0:
                                self.lazy_expand(child, preload=True, depth=depth - 1)
                        else:
                            editor = self.create_editor(field, elem, (value, i))
                            child = QTreeWidgetItem(item, [item_text])
                            self.tree.setItemWidget(child, 1, editor)
                            # 存储为 (field, (value, i))
                            self.editor_map[id(child)] = (field, (value, i), editor)
                elif field.type == field.TYPE_MESSAGE:
                    self.populate_tree(item, value, depth)

    def create_editor(self, field, value, context):
        """根据字段类型创建编辑器（使用缩放比例）"""
        # 创建基础编辑器（根据类型）
        ft = field.type
        if ft in (field.TYPE_INT32, field.TYPE_INT64,
                  field.TYPE_UINT32, field.TYPE_UINT64,
                  field.TYPE_SINT32, field.TYPE_SINT64,
                  field.TYPE_FIXED32, field.TYPE_FIXED64,
                  field.TYPE_SFIXED32, field.TYPE_SFIXED64):
            spin = QSpinBox()
            spin.setRange(-2**31, 2**31 - 1)
            spin.setValue(int(value))
            spin.valueChanged.connect(lambda v, f=field, c=context: self.update_field_value(f, v, c))
            spin.setMinimumHeight(int(25 * self.scale_factor))
            return spin
        elif ft == field.TYPE_FLOAT or ft == field.TYPE_DOUBLE:
            dbl = QDoubleSpinBox()
            dbl.setRange(-1e10, 1e10)
            dbl.setDecimals(6)
            dbl.setValue(float(value))
            dbl.valueChanged.connect(lambda v, f=field, c=context: self.update_field_value(f, v, c))
            dbl.setMinimumHeight(int(25 * self.scale_factor))
            return dbl
        elif ft == field.TYPE_BOOL:
            chk = QCheckBox()
            chk.setChecked(bool(value))
            chk.stateChanged.connect(lambda state, f=field, c=context: self.update_field_value(f, bool(state), c))
            return chk
        elif ft == field.TYPE_ENUM:
            combo = QComboBoxWidget()
            combo.setMinimumHeight(int(25 * self.scale_factor))
            enum_desc = field.enum_type
            for enum_val in enum_desc.values:
                combo.addItem(enum_val.name, enum_val.number)
            idx = combo.findData(value)
            if idx >= 0:
                combo.setCurrentIndex(idx)
            combo.currentIndexChanged.connect(lambda i, f=field, c=context: self.update_field_value(f, combo.itemData(i), c))
            return combo
        else:
            line = QLineEdit()
            line.setText(str(value))
            line.textChanged.connect(lambda text, f=field, c=context: self.update_field_value(f, text, c))
            line.setMinimumHeight(int(25 * self.scale_factor))
            return line

    def update_field_value(self, field, value, context):
        """更新字段值"""
        if isinstance(context, tuple):
            # context 是 (list, index)
            field_list, index = context
            # 更新列表中的特定元素
            field_list[index] = value
        else:
            # 普通字段更新
            setattr(context, field.name, value)

    def save_bin(self):
        """保存为 .bin 文件"""
        if not self.message_instance:
            QMessageBox.warning(
                self,
                "无消息实例",
                "请先加载 .bin 文件"
            )
            self.update_status("错误：无消息实例可保存")
            return
            
        path, _ = QFileDialog.getSaveFileName(
            self, 
            "保存 .bin 文件", 
            "output.bin", 
            "Binary Files (*.*)"
        )
        
        if not path:
            self.update_status("已取消保存 .bin 文件")
            return
            
        try:
            with open(path, "wb") as f:
                f.write(self.message_instance.SerializeToString())
            self.update_status(f"成功保存为: {path}")
        except Exception as e:
            QMessageBox.critical(
                self,
                "保存失败",
                f"保存 .bin 文件时出错: {str(e)}"
            )
            self.update_status(f"保存失败: {str(e)}")

    def expand_all(self):
        """手动展开所有节点（可能较慢）"""
        self._recursive_expand(self.tree.invisibleRootItem())
        self._invalidate_cache()  # 缓存失效
        self.update_status("已展开所有节点")

    def _recursive_expand(self, item):
        """递归展开 item 下的所有子节点"""
        if item.childCount() == 0 and item.data(0, 1000):
            self.tree.expandItem(item)  # 触发 lazy_expand
        for i in range(item.childCount()):
            self._recursive_expand(item.child(i))

    def collapse_all(self):
        """折叠所有节点"""
        self.tree.collapseAll()
        self._invalidate_cache()
        self.update_status("已折叠所有节点")

    def _invalidate_cache(self):
        """清空缓存的 item 列表（在树内容改变后调用）"""
        self._all_items_cache = None

    def _get_all_loaded_items(self, parent=None):
        """收集当前已加载（可见）的所有 item，不使用强制展开"""
        if self._all_items_cache is not None:
            return self._all_items_cache

        items = []
        def traverse(item):
            items.append(item)
            for i in range(item.childCount()):
                traverse(item.child(i))

        traverse(self.tree.invisibleRootItem())
        self._all_items_cache = items
        return items

    def _expand_all_items(self, parent=None):
        """递归展开所有节点（强制加载延迟数据）"""
        if parent is None:
            parent = self.tree.invisibleRootItem()
        for i in range(parent.childCount()):
            item = parent.child(i)
            # 如果未展开且有子数据，强制展开加载
            if item.childCount() == 0 and item.data(0, 1000):
                self.tree.expandItem(item)  # 触发 lazy_expand
            self._expand_all_items(item)

    def _collect_all_items(self, parent=None, items=None):
        """递归收集所有可见 item（用于搜索）"""
        if parent is None:
            parent = self.tree.invisibleRootItem()
            items = []
        for i in range(parent.childCount()):
            item = parent.child(i)
            items.append(item)
            self._collect_all_items(item, items)
        return items if parent is self.tree.invisibleRootItem() else items

    def search(self, direction='next'):
        """搜索已加载的节点（不自动展开）"""
        keyword = self.search_input.text().strip()
        if not keyword:
            self.update_status("请输入搜索关键词")
            return

        items = self._get_all_loaded_items()
        if not items:
            self.update_status("树中没有已加载的节点")
            return

        # 查找匹配项
        matches = []
        for item in items:
            # 注意处理有编辑器的 item（其第1列被 widget 占用，文本可能为空）
            text0 = item.text(0)
            text1 = item.text(1)
            # 如果第1列有编辑器，尝试从 editor 中获取值（可选）
            if id(item) in self.editor_map:
                # 从编辑器获取当前值作为搜索文本（略复杂，可先忽略）
                pass
            if keyword.lower() in text0.lower() or keyword.lower() in text1.lower():
                matches.append(item)

        if not matches:
            self.update_status(f"在当前已加载节点中未找到: {keyword}")
            return

        current = self.tree.currentItem()
        if current in matches:
            idx = matches.index(current)
        else:
            idx = -1

        if direction == 'next':
            new_idx = (idx + 1) % len(matches)
        else:
            new_idx = (idx - 1) % len(matches)

        target = matches[new_idx]
        self.tree.setCurrentItem(target)
        self.tree.scrollToItem(target, QTreeWidget.PositionAtCenter)
        self.update_status(f"匹配 {new_idx+1}/{len(matches)}: {target.text(0)}")

    def search_next(self):
        self.search(direction='next')

    def search_prev(self):
        self.search(direction='prev')

if __name__ == "__main__":
    # 启用高 DPI 缩放支持
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    app = QApplication(sys.argv)
    translator = QTranslator()
    if translator.load("qt_zh_CN", QLibraryInfo.location(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    # 设置应用程序样式
    app.setWindowIcon(QIcon(resource_path("f.ico")))
    app.setStyle(QStyleFactory.create("Fusion"))
    
    editor = ProtoBinEditor()
    editor.show()
    sys.exit(app.exec_())