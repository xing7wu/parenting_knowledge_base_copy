from pymilvus import DataType

from app.clients.milvus_client import get_milvus_client
from app.import_process.agent.state import ImportGraphState
from app.lm.embedding import get_bge_m3_client, generate_embeddings
from app.utils.task_utils import add_running_task, add_done_task
from app.utils.logger import logger, node_log, step_log
from app.conf.milvus_config import milvus_config


@step_log("step_1_validate")
def step_1_validate(state):
    chunks = state['chunks']
    if not chunks:
        logger.error(f"state[chunks]为空，无法继续业务处理！")
        raise ValueError("chunks为空，无法继续业务处理！")

    return chunks


@step_log("step_2_embedding_chunks")
def step_2_embedding_chunks(chunks):
    total = len(chunks)
    step = 5

    final_chunks = []
    for index in range(0, total, step):
        try:
            step_chunks = chunks[index:index + step]

            spliced_content_list = []
            for chunk in step_chunks:
                item_name = chunk['item_name']
                content = chunk['content']
                spliced_content = f"主体:{item_name},内容:{content}" if item_name else content
                spliced_content_list.append(spliced_content)
            embedding_result = generate_embeddings(spliced_content_list)

            for i, chunk in enumerate(step_chunks):
                chunk_new = chunk.copy()  # todo 浅拷贝  2026.5.16感觉这里不用拷贝
                chunk_new['dense_vector'] = embedding_result['dense'][i]
                chunk_new['sparse_vector'] = embedding_result['sparse'][i]
                final_chunks.append(chunk_new)
        except Exception as e:
            logger.warning(f"chunks向量化index= {index}时发生错误，跳过并继续执行，错误信息：{str(e)}")
            continue

    return final_chunks


@step_log('step_3_insert_milvus')
def step_3_insert_milvus(chunks, item_name):
    milvus_client = get_milvus_client()

    if not milvus_client.has_collection(collection_name=milvus_config.chunks_collection):
        schema = milvus_client.create_schema(
            enable_dynamic_field=True,
        )
        schema.add_field(field_name="chunk_id", datatype=DataType.INT64, is_primary=True, auto_id=True)
        schema.add_field(field_name="file_title", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="item_name", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="title", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="parent_title", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="part", datatype=DataType.INT8)
        schema.add_field(field_name="content", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="dense_vector", datatype=DataType.FLOAT_VECTOR, dim=1024)
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)

        index_params = milvus_client.prepare_index_params()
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

        milvus_client.create_collection(
            collection_name=milvus_config.chunks_collection,
            schema=schema,
            index_params=index_params
        )
    else:
        milvus_client.delete(collection_name=milvus_config.chunks_collection,
                             filter=f"item_name=='{item_name}'")

    insert_result = milvus_client.insert(
        collection_name=milvus_config.chunks_collection,
        data=chunks
    )
    insert_count = insert_result.get("insert_count", 0)
    logger.info(f"chunks插入milvus成功！总条数：{insert_count}")


@node_log("node_chunks_insert_milvus")
def node_chunks_insert_milvus(state: ImportGraphState) -> ImportGraphState:
    """
    作用: chunks插入milvus
    """
    add_running_task(state['task_id'], "node_chunks_insert_milvus")

    # 校验
    chunks = step_1_validate(state)

    # chunks向量化
    chunks = step_2_embedding_chunks(chunks)

    item_name = state['item_name']
    # insert milvus
    step_3_insert_milvus(chunks, item_name)

    # 更新state
    state['chunks'] = chunks

    add_done_task(state['task_id'], "node_chunks_insert_milvus")
    return state


if __name__ == '__main__':
    pass
