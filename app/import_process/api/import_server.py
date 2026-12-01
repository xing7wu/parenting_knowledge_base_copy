"""
import api
"""
from pathlib import Path
import uuid
import uvicorn
from fastapi import FastAPI, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from starlette.middleware.cors import CORSMiddleware
from datetime import datetime
from typing import Any

from app.utils.logger import logger, PROJECT_ROOT
from app.import_process.agent.state import get_default_state
from app.utils.task_utils import *
from app.import_process.agent.main_graph import kb_import_app

app = FastAPI(title="import service", description="文件导入接口")

# 跨域配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# 页面
@app.get("/import/html")
def import_html():
    html_path = Path(__file__).resolve().parent.parent / "page" / "import.html"

    if not html_path.exists():
        logger.error(f"找不到html文件，返回404")
        raise HTTPException(status_code=404, detail="没有找到对应的页面文件...")

    return FileResponse(
        path=html_path
    )


def invoke_import_graph(task_id: str, local_dir: str, local_file_path: str):
    try:
        update_task_status(task_id, TASK_STATUS_PROCESSING)

        state = get_default_state()
        state["task_id"] = task_id
        state["local_dir"] = local_dir
        state["local_file_path"] = local_file_path

        kb_import_app.invoke(state)

        update_task_status(task_id, TASK_STATUS_COMPLETED)  # 任务结束状态 解析成功
    except Exception as e:
        update_task_status(task_id, TASK_STATUS_FAILED)  # 任务失败状态 解析失败
        logger.exception(f"task_id={task_id}任务的导入流程发生异常，异常信息：{str(e)}")


# 上传
@app.post("/import/upload")
async def upload(backgroundtasks: BackgroundTasks, files: List[UploadFile] = File(...)):
    task_ids = []
    local_dir_obj = PROJECT_ROOT / "outputs" / datetime.now().strftime("%Y%m%d")

    for file in files:
        task_id = str(uuid.uuid4())
        task_ids.append(task_id)

        local_dir_obj = local_dir_obj / task_id  # 完整local_dir
        local_dir_obj.mkdir(parents=True, exist_ok=True)

        local_file_path_obj = local_dir_obj / file.filename
        # 读取文件字节 , file.file是SpooledTemporaryFile 不能直接写出! 否则出现异常!
        # local_file_path_obj.write_bytes(file.file)
        file_bytes = await file.read()
        local_file_path_obj.write_bytes(file_bytes)

        backgroundtasks.add_task(invoke_import_graph,
                                 task_id=task_id,
                                 local_dir=str(local_dir_obj),
                                 local_file_path=str(local_file_path_obj)
                                 )

    return {
        "code": 200,
        "message": "文件已经上传成功,正在处理解析中....",
        "task_ids": task_ids
    }


# 查询状态
@app.get("/status/{task_id}", summary="任务状态查询", description="根据task_id查询单个文件的处理进度和全局状态")
# todo 感觉这里异步还是同步没啥区别
async def get_task_progress(task_id: str):
    task_status_info: Dict[str, Any] = {
        "code": 200,
        "task_id": task_id,
        "status": get_task_status(task_id),  # 任务全局状态：pending/processing/completed/failed
        "done_list": get_done_task_list(task_id),  # 已完成的节点/阶段列表
        "running_list": get_running_task_list(task_id)  # 正在运行的节点/阶段列表
    }

    logger.info(
        f"[{task_id}] 任务状态查询，当前状态：{task_status_info['status']}，已完成节点：{task_status_info['done_list']}")
    return task_status_info


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8001
    )
