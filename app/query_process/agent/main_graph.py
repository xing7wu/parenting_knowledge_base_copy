from langgraph.graph import StateGraph, END

from app.query_process.agent.nodes.node_07_answer_output import node_answer_output
from app.query_process.agent.nodes.node_01_item_name_confirm import node_item_name_confirm
from app.query_process.agent.nodes.node_06_rerank import node_rerank
from app.query_process.agent.nodes.node_05_rrf import node_rrf
from app.query_process.agent.nodes.node_02_search_embedding import node_search_embedding
from app.query_process.agent.nodes.node_03_search_embedding_hyde import node_search_embedding_hyde
from app.query_process.agent.nodes.node_04_web_search_mcp import node_web_search_mcp
from app.query_process.agent.state import QueryGraphState
from app.utils.logger import logger

# 1. 定义状态图对象
query_graph = StateGraph(QueryGraphState)

# 2. 添加节点信息
query_graph.add_node("node_item_name_confirm", node_item_name_confirm)
query_graph.add_node("node_search_embedding", node_search_embedding)
query_graph.add_node("node_search_embedding_hyde", node_search_embedding_hyde)
query_graph.add_node("node_web_search_mcp", node_web_search_mcp)
query_graph.add_node("node_rrf", node_rrf)
query_graph.add_node("node_rerank", node_rerank)
query_graph.add_node("node_answer_output", node_answer_output)

# 3. 指定入口节点
query_graph.set_entry_point("node_item_name_confirm")


def node_item_name_confirm_after_router(state: QueryGraphState):
    if state['answer']:
        logger.warning(f"state[answer]非空：{state['answer']}，直接跳转至node_answer_output节点")
        return "node_answer_output"
    return "node_search_embedding", "node_search_embedding_hyde", "node_web_search_mcp"


# 4. 指定动态边
query_graph.add_conditional_edges("node_item_name_confirm",
                                  node_item_name_confirm_after_router,
                                  {
                                      # 注意：冒号前的是node_item_name_confirm_after_router return的
                                      #      冒号后的是添加节点时定义的名字，不是函数名
                                      "node_answer_output": "node_answer_output",
                                      "node_search_embedding": "node_search_embedding",
                                      "node_search_embedding_hyde": "node_search_embedding_hyde",
                                      "node_web_search_mcp": "node_web_search_mcp"
                                  })

# 5. 指定静态边
query_graph.add_edge("node_search_embedding", "node_rrf")
query_graph.add_edge("node_search_embedding_hyde", "node_rrf")
query_graph.add_edge("node_web_search_mcp", "node_rrf")
query_graph.add_edge("node_rrf", "node_rerank")
query_graph.add_edge("node_rerank", "node_answer_output")
query_graph.add_edge("node_answer_output", END)

# 6. 编译图对象
query_app = query_graph.compile()
