import json
import os
import re
from pathlib import Path
from typing import Tuple, List, Dict
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.utils.logger import logger, node_log, step_log
from app.import_process.agent.state import ImportGraphState
from app.utils.task_utils import add_running_task, add_done_task

# ====================== 全局配置（可根据模型调整）======================
# 触发二次切割阈值
CHUNK_MAX_SIZE = 500
# 二次切割 单个文本最大长度
CHUNK_SIZE = 200
# 二次切割 块之间重叠长度
CHUNK_OVERLAP = 20


@step_log("step_1_validate")
def step_1_validate(state) -> Tuple[str, str]:
    md_content = state['md_content']
    file_title = state['file_title']
    md_path = state['md_path']

    if not md_content:
        logger.warning(f"没有从state读取到md_content内容，使用md_path尝试再次读取")
        if md_path:
            md_content = Path(md_path).read_text(encoding="utf-8")
            state['md_content'] = md_content
        if not md_content:
            logger.error(f"使用md_path读取不到md_content，终止执行！")
            raise ValueError("使用md_path读取不到md_content，终止执行！")

    if not file_title:
        if md_path:
            file_title = Path(md_path).stem
        if not file_title:
            file_title = "default"
        state['file_title'] = file_title

    return md_content, file_title


@step_log("step_2_split")
def step_2_split(md_content, file_title) -> List[Dict[str, str]]:
    lines = md_content.split("\n")  # 按行分割md
    reg = re.compile(r"^\s*#{1,6}\s.+")  # 标题正则表达式
    title = None
    lines_list = []
    chunk_count = 0
    chunks = []  # 最终结果

    # 循环处理每行数据
    for line in lines:
        # 如果是标题行
        if reg.match(line):
            if lines_list:
                chunks.append({
                    "content": "\n".join(lines_list),
                    "title": title,
                    "file_title": file_title
                })
                chunk_count += 1
                lines_list = []
            title = line
        # 如果是非标题行
        else:
            if not line == "":
                lines_list.append(line)

    # 循环后结束后需要手动处理最后一个标题下的内容
    if lines_list:
        chunks.append({
            "content": "\n".join(lines_list),
            "title": title,
            "file_title": file_title
        })
    chunk_count += 1

    logger.info(f"完成语义切割，切块数量：{chunk_count}")
    return chunks


@step_log("step_3_sec_split")
def step_3_sec_split(chunks) -> List[Dict[str, str]]:
    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", "。", "！", "；", " "],
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )

    final_chunks = []
    for chunk in chunks:
        content = chunk['content']
        if len(content) <= CHUNK_MAX_SIZE:
            # 不需要切
            # 补齐 parent_title part
            chunk["parent_title"] = chunk["title"]
            chunk["part"] = 1
            final_chunks.append(chunk)
        else:
            # 需要再切
            # 补齐 parent_title part
            split_content = splitter.split_text(content)
            for index, text in enumerate(split_content, start=1):
                final_chunks.append({
                    "content": text,
                    "title": f"{chunk['title']}_{index}",
                    "file_title": chunk["file_title"],
                    "parent_title": chunk["title"],
                    "part": index
                })

    return final_chunks


@step_log("step_4_backup_chunks")
def step_4_backup_chunks(chunks, md_path):
    chunks_path_obj = Path(md_path).parent / "chunks.json"
    # 记住 ↓ 这种语法
    chunks_path_obj.write_text(json.dumps(chunks, ensure_ascii=False, indent=4), encoding="utf-8")


@node_log("node_md_split")
def node_md_split(state: ImportGraphState) -> ImportGraphState:
    """
    节点: md切分
    """
    add_running_task(state['task_id'], "node_md_split")

    # 校验
    md_content, file_title = step_1_validate(state)

    # md_content内容清洗，处理不同操作系统之间换行符差异
    md_content = md_content.replace("\r\n", "\n").replace("\r", "\n")

    # 第一次切割：语义切
    chunks = step_2_split(md_content, file_title)

    # 第二次切割：分隔符切
    chunks = step_3_sec_split(chunks)

    # 备份chunks
    step_4_backup_chunks(chunks, state['md_path'])

    # 更新state
    state["chunks"] = chunks

    add_done_task(state['task_id'], "node_md_split")
    return state


if __name__ == '__main__':
    from app.utils.path_utils import PROJECT_ROOT
    from app.import_process.agent.nodes.node_03_md_img import node_md_img

    logger.info("开始本地测试 - MD切分全流程")
    # 测试MD文件路径（需手动将测试文件放入对应目录）
    test_md_name = os.path.join("儿童性格心理学-上篇_new.md")
    test_md_path = os.path.join(PROJECT_ROOT, r"outputs\儿童性格心理学-上篇", test_md_name)

    # 校验测试文件是否存在
    if not os.path.exists(test_md_path):
        logger.error(f"本地测试 - 测试文件不存在：{test_md_path}")
        logger.info("请检查文件路径，或手动将测试MD文件放入项目根目录的output目录下")
    else:
        test_state = {
            "md_path": test_md_path,
            "task_id": "test_task_123456",
            "md_content": "",
            "file_title": ""
        }

        # 执行核心处理流程
        result_state = node_md_split(test_state)
        result_chunks = result_state.get("chunks", [])
        logger.info(f"✅ 测试成功：最终生成{len(result_chunks)}个有效chunk：{result_chunks}")
