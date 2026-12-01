import uvicorn
from fastapi import FastAPI, BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware
from mimetypes import guess_type

from app.utils.logger import logger, PROJECT_ROOT
from app.query_process.agent.state import create_query_default_state
from app.utils.task_utils import *
from app.utils.sse_utils import create_sse_queue, SSEEvent, sse_generator
from app.clients.mongo_client import *
from app.query_process.agent.main_graph import query_app

# 定义fastapi对象
app = FastAPI(title="query service", description="育儿智库查询服务")

# 跨域配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# 页面
@app.get("/query/html")
def return_query_html():
    html_path_obj = PROJECT_ROOT / "app" / "query_process" / "page" / "chat.html"

    if not html_path_obj.exists():
        logger.error(f"html不存在，无法返回页面")
        raise HTTPException(status_code=404, detail=f"html不存在，无法返回页面")

    return FileResponse(
        path=html_path_obj,
        media_type=guess_type(html_path_obj.name)[0]
    )


# health
@app.get("/health")
def health():
    return {
        "ok": True
    }


# 定义接口接收的数据结构
class QueryRequest(BaseModel):
    """查询请求数据结构"""
    query: str = Field(..., description="查询内容")
    session_id: str = Field(None, description="会话ID")
    is_stream: bool = Field(False, description="是否流式返回")


# 同步方法
def run_query_graph(session_id: str, query: str, is_stream: bool):
    try:
        # 清空任务
        clear_task(session_id)

        update_task_status(session_id, TASK_STATUS_PROCESSING, is_stream)
        initial_state = (
            create_query_default_state(session_id=session_id,
                                       original_query=query,
                                       is_stream=is_stream))
        state = query_app.invoke(initial_state)
        update_task_status(session_id, TASK_STATUS_COMPLETED, is_stream)

        image_urls = state['image_urls']
        # final事件一定最后推送, 因为他会关闭本次流
        push_to_session(
            session_id,
            SSEEvent.FINAL,
            {
                "answer": get_task_result(session_id, "answer"),
                "status": "completed",
                "image_urls": image_urls
            }
        )
    except Exception as e:
        logger.exception(f"执行{session_id}对应查询问题：{query}，失败！错误信息：{str(e)}")
        update_task_status(session_id, TASK_STATUS_FAILED, is_stream)


# query
@app.post("/query")
async def query(query_request: QueryRequest, backgroundtasks: BackgroundTasks):
    is_stream = query_request.is_stream
    session_id = query_request.session_id
    query = query_request.query

    # 判定是否异步执行(流式)
    if is_stream:
        create_sse_queue(session_id)  # [sse -> queue ]

        backgroundtasks.add_task(run_query_graph, session_id, query, is_stream)

        return {"message": "结果正在处理中...", "session_id": session_id}
    else:
        run_query_graph(session_id, query, is_stream)
        # 获取结果
        answer = get_task_result(session_id, "answer")

        return {"message": "处理完成！",
                "session_id": session_id,
                "answer": answer,
                "done_list": get_done_task_list(session_id)}


# 流式获取结果
@app.get("/stream/{session_id}")
async def stream_query_result(session_id: str, request: Request):
    return StreamingResponse(
        sse_generator(session_id, request),
        # 不指定media_type的话，默认为json
        media_type="text/event-stream"
    )


# 查询历史聊天记录
@app.get("/history/{session_id}")
def get_history(session_id: str, limit: int = 10):
    records = get_recent_messages(session_id, limit=limit)

    items = []
    for r in records:
        items.append({
            "_id": str(r.get("_id")) if r.get("_id") is not None else "",
            "session_id": r.get("session_id", ""),
            "role": r.get("role", ""),
            "text": r.get("text", ""),
            "rewritten_query": r.get("rewritten_query", ""),
            "item_names": r.get("item_names", []),
            "ts": r.get("ts")
        })
    return {
        "session_id": session_id,
        "items": items
    }


# 清空历史聊天记录
@app.delete("/history/{session_id}")
def delete_history(session_id: str):
    delete_count = clear_history(session_id)

    return {
        "message": f"删除：{session_id}会话对应的聊天记录成功",
        "delete_count": delete_count
    }


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8002
    )
