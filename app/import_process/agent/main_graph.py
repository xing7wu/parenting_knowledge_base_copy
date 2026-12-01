from dotenv import load_dotenv
from langgraph.graph import StateGraph, END, START

from app.utils.logger import logger
from app.import_process.agent.state import ImportGraphState, create_default_state
from app.import_process.agent.nodes.node_01_entry import node_entry
from app.import_process.agent.nodes.node_02_pdf_to_md import node_pdf_to_md
from app.import_process.agent.nodes.node_03_md_img import node_md_img
from app.import_process.agent.nodes.node_04_md_split import node_md_split
from app.import_process.agent.nodes.node_05_item_name_recognition import node_item_name_recognition
from app.import_process.agent.nodes.node_06_chunks_insert_milvus import node_chunks_insert_milvus

load_dotenv()

# 1. 定义状态图对象,并且指定全局state类型
workflow = StateGraph(ImportGraphState)

# 2. 添加节点
workflow.add_node("node_entry", node_entry)
workflow.add_node("node_pdf_to_md", node_pdf_to_md)
workflow.add_node("node_md_img", node_md_img)
workflow.add_node("node_md_split", node_md_split)
workflow.add_node("node_item_name_recognition", node_item_name_recognition)
workflow.add_node("node_chunks_insert_milvus", node_chunks_insert_milvus)

# 3. 添加边
#   3.1 指定入口节点
# workflow.add_edge(START,"node_entry")
workflow.set_entry_point("node_entry")


#   3.2 设置入口节点后的条件边
def after_entry_node(state: ImportGraphState):
    if state['is_md_read_enabled']:
        return "node_md_img"
    elif state['is_pdf_read_enabled']:
        return "node_pdf_to_md"
    else:
        return END


"""
添加条件边
  参数1: 原节点
  参数2: 路由函数
  参数3: path_map [可选] 推荐
        什么时候可以省略: 路由函数返回的字符串刚好等于目标节点名称 可以省略 path_map 
        什么时候不能省略: 1. 路由函数返回的字符串不等于节点名称的时候 2. 如果你想要显示的打印图的结构必须显示添加
"""
workflow.add_conditional_edges("node_entry", after_entry_node, {
    "node_md_img": "node_md_img",
    "node_pdf_to_md": "node_pdf_to_md",
    END: END
})

#   3.3 设置静态边
workflow.add_edge("node_pdf_to_md", "node_md_img")
workflow.add_edge("node_md_img", "node_md_split")
workflow.add_edge("node_md_split", "node_item_name_recognition")
workflow.add_edge("node_item_name_recognition", "node_chunks_insert_milvus")
workflow.add_edge("node_chunks_insert_milvus", END)

# 4. 编译图对象
kb_import_app = workflow.compile()

if __name__ == "__main__":
    from app.utils.path_utils import PROJECT_ROOT
    import os

    # 全流程测试：验证PDF导入→Milvus入库→KG导入完整链路
    logger.info("===== 开始执行知识图谱导入全流程测试 =====")

    # 1. 构造测试文件路径（复用你项目的doc目录，和pdf2md测试文件一致）
    test_pdf_name = os.path.join("儿童性格心理学-上篇.pdf")
    test_pdf_path = os.path.join(PROJECT_ROOT, "docs", test_pdf_name)

    # 2. 构造输出目录（存放MD/图片等中间文件）
    test_output_dir = os.path.join(PROJECT_ROOT, "outputs")
    os.makedirs(test_output_dir, exist_ok=True)  # 不存在则创建

    # 3. 校验测试PDF文件是否存在
    if not os.path.exists(test_pdf_path):
        logger.error(f"全流程测试失败：测试PDF文件不存在，路径：{test_pdf_path}")
        logger.info("请检查文件路径，或手动将测试文件放入项目根目录的doc文件夹中")
    else:
        test_state = ImportGraphState({
            "task_id": "test_kb_import_workflow_001",  # 测试任务ID
            "local_file_path": test_pdf_path,  # 测试PDF文件路径
            "local_dir": test_output_dir,  # 中间文件输出目录
            "is_pdf_read_enabled": False,  # pdf标识
            "is_md_read_enabled": False  # md标识
        })

        try:
            logger.info(f"测试任务启动，PDF文件路径：{test_pdf_path}")
            logger.info(f"中间文件输出目录：{test_output_dir}")

            # 4. 执行LangGraph全流程（流式执行，打印节点执行进度）
            final_state = None
            for step in kb_import_app.stream(test_state, stream_mode="values"):
                # 打印当前执行完成的节点（流式输出更直观）
                current_node = list(step.keys())[-1] if step else "未知节点"
                logger.info(f"✅ 节点执行完成：{current_node}")
                final_state = step  # 保存最终状态

            # 5. 全流程执行完成，结果预览和核心指标打印
            if final_state:
                logger.info("-" * 80)
                logger.info("===== 全流程测试执行成功，核心结果预览 =====")
                # 提取核心结果指标
                chunks = final_state.get("chunks", [])
                chunk_count = len(chunks)
                md_content = final_state.get("md_content", "")[:150]  # MD内容前150字符
                has_embedding = all("dense_vector" in c and "sparse_vector" in c for c in chunks) if chunks else False
                has_chunk_id = all("chunk_id" in c for c in chunks) if chunks else False

                # 打印核心指标
                logger.info(f"📄 PDF转MD内容预览（前150字符）：{md_content}...")
                logger.info(f"📝 文档切分总切片数：{chunk_count}")
                logger.info(f"🔍 所有切片是否完成向量化：{'是' if has_embedding else '否'}")
                logger.info(f"🗄️ 所有切片是否完成Milvus入库（含chunk_id）：{'是' if has_chunk_id else '否'}")
                logger.info(f"📂 最终状态包含的核心键：{list(final_state.keys())}")
                logger.info("-" * 80)
        except Exception as e:
            logger.exception(f"===== 全流程测试运行失败 =====")
    logger.info("===== 知识图谱导入全流程测试结束 =====")
