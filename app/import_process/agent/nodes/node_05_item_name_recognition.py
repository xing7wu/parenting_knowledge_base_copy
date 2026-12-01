from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from pymilvus import DataType

from app.import_process.agent.state import ImportGraphState
from app.clients.milvus_client import get_milvus_client
from app.conf.milvus_config import milvus_config
from app.lm.llm import get_llm_client
from app.lm.embedding import generate_embeddings
from app.utils.task_utils import add_running_task, add_done_task
from app.utils.logger import logger, node_log, step_log
from app.utils.load_prompt_utils import load_prompt

# -------------- 配置参数 --------------
# 用于生成item_name的chunk数量
CHUNK_COUNT = 5
# 模型上下文字符数上限
CONTEXT_TOTAL_MAX_CHARS = 10000


@step_log('step_1_validate')
def step_1_validate(state):
    chunks = state['chunks']
    file_title = state['file_title']

    if not chunks:
        logger.error(f"chunks没有内容，无法继续业务！")
        raise ValueError("chunks没有内容，无法继续业务！")
    if not file_title:
        logger.warning(f"file_title为空，初始化为'default_title'")
        file_title = "default_title"

    return chunks, file_title


@step_log('step_2_generate_item_name')
def step_2_generate_item_name(chunks, file_title) -> str:
    # 截取文档开头的chunks，因为开头价值高
    current_chunks = chunks[:CHUNK_COUNT]

    chunk_str_list = []
    for index, chunk in enumerate(current_chunks, start=1):
        chunk_str_list.append(f"切片:{index},标题:{chunk['title']},内容:{chunk['content']}")

    # 拼接contxt
    context = "\n".join(chunk_str_list)
    # 截取context
    context = context[:CONTEXT_TOTAL_MAX_CHARS]
    # 拼接提示词
    system_prompt = load_prompt("product_recognition_system")
    user_prompt = load_prompt("item_name_recognition", file_title=file_title, context=context)

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt)
    ]
    llm = get_llm_client()
    chains = llm | StrOutputParser()
    item_name = chains.invoke(messages)

    if not item_name:
        item_name = file_title

    return item_name


@step_log('step_3_insert_milvus')
def step_3_insert_milvus(item_name, file_title, dense_vector, sparse_vector):
    milvus_client = get_milvus_client()

    if not milvus_client.has_collection(collection_name=milvus_config.item_name_collection):
        schema = milvus_client.create_schema(
            enable_dynamic_field=True  # 是否可以传入没有声明的字段
        )

        # 声明字段
        schema.add_field(field_name="item_name_id", datatype=DataType.INT64, is_primary=True, auto_id=True)
        schema.add_field(field_name="file_title", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="item_name", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="dense_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)  # dim根据嵌入模型调整
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)

        # 创建列索引
        index_params = milvus_client.prepare_index_params()
        # todo 关注一下index_type和params这两个参数
        index_params.add_index(
            field_name="dense_vector",
            index_type="AUTOINDEX",
            index_name="dense_vector_index",
            metric_type="IP"
        )
        index_params.add_index(
            field_name="sparse_vector",
            index_type="SPARSE_INVERTED_INDEX",
            index_name="sparse_vector_index",
            metric_type="IP",
            params={"inverted_index_algo": "DAAT_MAXSCORE"}
        )

        # 创建集合
        milvus_client.create_collection(
            collection_name=milvus_config.item_name_collection,
            schema=schema,
            index_params=index_params
        )
    else:
        milvus_client.delete(collection_name=milvus_config.item_name_collection, filter=f"item_name == '{item_name}'")

    data = [
        {
            "file_title": file_title,
            "item_name": item_name,
            "dense_vector": dense_vector,
            "sparse_vector": sparse_vector
        }
    ]
    milvus_client.insert(collection_name=milvus_config.item_name_collection, data=data)


@node_log("node_item_name_recognition")
def node_item_name_recognition(state: ImportGraphState) -> ImportGraphState:
    """
    节点: 主体识别
    """
    add_running_task(state['task_id'], "node_item_name_recognition")

    # 校验
    chunks, file_title = step_1_validate(state)

    # 调用模型生成item_name
    item_name = step_2_generate_item_name(chunks, file_title)

    # item_name生成稠密和稀疏向量
    result = generate_embeddings([item_name])
    dense_vector = result['dense'][0]
    sparse_vector = result['sparse'][0]

    # insert milvus
    step_3_insert_milvus(item_name, file_title, dense_vector, sparse_vector)

    # 更新state
    state['item_name'] = item_name
    for chunk in chunks:
        chunk['item_name'] = item_name
    state['chunks'] = chunks

    add_done_task(state['task_id'], "node_item_name_recognition")
    return state


if __name__ == "__main__":
    pass
