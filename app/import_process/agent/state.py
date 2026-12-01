from typing import TypedDict
import copy


class ImportGraphState(TypedDict):
    """
    图的状态定义，包含所有节点生产和消费的数据字段。
    """

    task_id: str  # 任务唯一ID，用于追踪日志

    # --- 流程控制标记 ---
    is_md_read_enabled: bool  # 是否启用 Markdown 读取路径
    is_pdf_read_enabled: bool  # 是否启用 PDF 读取路径

    # --- 路径相关 ---
    local_dir: str  # 输入文件目录
    local_file_path: str  # 输入文件路径
    file_title: str  # 文件标题（去后缀）
    pdf_path: str  # PDF 文件路径
    md_path: str  # Markdown 文件路径

    # --- 内容数据 ---
    item_name: str  # 识别出的主体名称 (如: "万用表")，用于增强检索
    md_content: str  # Markdown 的全文内容
    chunks: list  # 切片后的文本列表，包含 metadata


# 定义图状态的默认初始值
graph_default_state: ImportGraphState = {
    "task_id": "",
    "is_pdf_read_enabled": False,
    "is_md_read_enabled": False,
    "local_dir": "",
    "local_file_path": "",
    "file_title": "",
    "pdf_path": "",
    "md_path": "",
    "item_name": "",
    "md_content": "",
    "chunks": []
}


def create_default_state(**overrides) -> ImportGraphState:
    """
    创建默认状态，支持覆盖
    Args:
        **overrides: 要覆盖的字段（关键字参数解包）
    Returns:
        新的状态实例
    Examples:
        state = create_default_state(task_id="task_001", local_file_path="doc.pdf")
    """

    # 默认状态
    state = copy.deepcopy(graph_default_state)
    # 用 overrides 覆盖默认值
    state.update(overrides)
    # 返回更新后的状态字典实例
    return state


def get_default_state() -> ImportGraphState:
    """
    返回一个新的状态实例，避免全局变量污染
    """
    return copy.deepcopy(graph_default_state)


if __name__ == "__main__":
    state1 = get_default_state()
    state2 = create_default_state(task_id="0001")
