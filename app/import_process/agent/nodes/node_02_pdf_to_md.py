import os
import shutil
import time
from pathlib import Path
import requests
from typing import Tuple

from app.utils.logger import logger, node_log, step_log
from app.import_process.agent.state import ImportGraphState, create_default_state
from app.utils.path_utils import PROJECT_ROOT
from app.utils.task_utils import add_running_task, add_done_task
from app.conf.mineru_config import mineru_config


@step_log("step_1_validate")
def step_1_validate(state) -> Tuple[Path, Path]:
    pdf_path = state['pdf_path']
    local_dir = state['local_dir']  # local_dir是本地存储输出文件的目录

    # 看下pdf_path字段有没有值
    if not pdf_path:
        logger.error(f"pdf_path的值为空！！")
        raise ValueError("pdf_path的值为空！！")

    pdf_path_obj = Path(pdf_path)
    # 看下pdf_path的pdf存不存在
    if not pdf_path_obj.exists():
        logger.error(f"pdf_path:{pdf_path_obj},没有文件存在!")
        raise FileNotFoundError(f"pdf_path:{pdf_path_obj},没有文件存在!")

    # 看下local_dir字段有没有值，没值就赋值
    if not local_dir:
        logger.warning(f"local_dir的值为空,使用默认值：{PROJECT_ROOT}/outputs")
        local_dir = PROJECT_ROOT / "outputs"
        state["local_dir"] = str(local_dir)

    local_dir_obj = Path(local_dir)
    # 看下local_dir存不存在，不存在就创建
    if not local_dir_obj.exists():
        # parents=True  可以创建多层结构文件夹
        # exist_ok=True 不存在才会创建，存在也不报错
        local_dir_obj.mkdir(parents=True, exist_ok=True)

    return pdf_path_obj, local_dir_obj


@step_log("step_2_convert")
def step_2_convert(pdf_path_obj, local_dir_obj, stem) -> str:
    if not mineru_config.base_url or not mineru_config.api_key:
        logger.error(f"MinerU配置错误，请检查MinerU配置！")
        raise ValueError("MinerU配置错误，请检查MinerU配置！")

    # 第一次请求：请求编号和上传pdf的地址
    # 步骤开始 =====================================================================================
    url = f"{mineru_config.base_url}/file-urls/batch"
    header = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {mineru_config.api_key}"
    }
    data = {
        "files": [
            {"name": f"{pdf_path_obj.stem}"}  # 名字随便取，只是个标识，不会根据名字做什么判断
        ],
        "model_version": "vlm"
    }

    response = requests.post(url, headers=header, json=data)
    if response.status_code != 200:
        logger.error(f"申请上传MinerU——接口失败，返回状态码为:{response.status_code}")
        raise RuntimeError(f"申请上传MinerU——接口失败，返回状态码为:{response.status_code}")

    result_dict = response.json()
    if result_dict['code'] != 0:
        logger.error(f"申请上传MinerU——业务失败，返回状态码为:{result_dict['code']}，失败信息:{result_dict['msg']}")
        raise RuntimeError(f"申请上传MinerU——业务失败，返回状态码为:{result_dict['code']}，失败信息:{result_dict['msg']}")
    # 步骤结束 =====================================================================================

    # 第二次请求：上传pdf
    # 步骤开始 =====================================================================================
    url = result_dict['data']['file_urls'][0]
    batch_id = result_dict['data']['batch_id']
    data = pdf_path_obj.read_bytes()

    # 使用session
    with requests.Session() as session:
        session.trust_env = False  # 纯净版的请求头,不随意携带代理的参数

        response = session.put(url, data=data)  # 注意：put相比于post来说，具有幂等性
        if response.status_code != 200:
            logger.error(f"pdf上传MinerU失败，返回状态码为：{response.status_code}")
            raise RuntimeError(f"pdf上传MinerU失败，返回状态码为：{response.status_code}")
    # 步骤结束 =====================================================================================

    # 第三次请求：请求下载pdf解析结果的地址
    # 步骤开始 =====================================================================================
    url = f"{mineru_config.base_url}/extract-results/batch/{batch_id}"
    zip_url = None
    timeout = 600  # 动态调整，单位秒（通常解析1页pdf0.5-1秒时间）
    interval_time = 3  # 轮询间隔时间
    start_time = time.time()

    while True:
        if time.time() - start_time > timeout:
            logger.error(f"MinerU解析pdf超时！")
            raise TimeoutError(f"MinerU解析pdf超时！")
        try:
            response = requests.get(url, headers=header)
        except Exception as e:
            logger.warning(f"拉取MinerU解析结果——网络异常，稍后重试")
            time.sleep(interval_time)
            continue

        if response.status_code != 200:
            # 轮询请求，服务器错误无所吊谓
            if 500 <= response.status_code < 600:
                time.sleep(interval_time)
                continue
            else:
                logger.error(f"拉取MinerU解析结果——接口失败，返回状态码为：{response.status_code}")
                raise RuntimeError(f"拉取MinerU解析结果——接口失败，返回状态码为：{response.status_code}")

        result_dict = response.json()
        if result_dict['code'] != 0:
            logger.error(
                f"拉取MinerU解析结果——业务失败，返回状态码为：{result_dict['code']}，失败信息：{result_dict['msg']}")
            raise RuntimeError(
                f"拉取MinerU解析结果——业务失败，返回状态码为：{result_dict['code']}，失败信息：{result_dict['msg']}")

        # 判断具体的解析情况
        extract_result = result_dict['data']['extract_result'][0]
        # done：已完成  failed：失败  其他：进行中
        if extract_result['state'] == 'done':
            zip_url = extract_result['full_zip_url']
            if not zip_url:
                logger.error(f"pdf解析完成，但接口返回的zip地址为空！")
                raise RuntimeError(f"pdf解析完成，但接口返回的zip地址为空！")
            break
        elif extract_result['state'] == 'failed':
            logger.error(f"pdf解析失败，失败信息：{extract_result['err_msg']}")
            raise RuntimeError(f"pdf解析失败，失败信息：{extract_result['err_msg']}")
        else:
            logger.warning(f"pdf解析进行中，状态:{extract_result['state']}")
            time.sleep(interval_time)
            continue
    # 步骤结束 =====================================================================================

    # 第四次请求：下载pdf解析结果
    # 步骤开始 =====================================================================================
    response = requests.get(zip_url, timeout=30)

    zip_path_obj = local_dir_obj / f"{stem}_result.zip"
    zip_path_obj.write_bytes(response.content)
    # 步骤结束 =====================================================================================

    # 解压 + 改名
    # 步骤开始 =====================================================================================
    unzip_dir_obj = local_dir_obj / stem
    if unzip_dir_obj.exists():
        # 自身也会删掉
        shutil.rmtree(unzip_dir_obj)
    unzip_dir_obj.mkdir(parents=True, exist_ok=True)

    shutil.unpack_archive(zip_path_obj, unzip_dir_obj)  # 参数1：压缩文件路径，参数2：解压目录

    # .rglob("*.md")匹配文件夹中所有的md文件，返回迭代器
    md_file_list = list(unzip_dir_obj.rglob("*.md"))
    if not md_file_list:
        logger.error(f"文件解压失败，在:{unzip_dir_obj}中没有任何md文件！")
        raise FileNotFoundError(f"文件解压失败，在:{unzip_dir_obj}中没有任何md文件！")

    # 由于mineru对md文件的命名问题 full.md (绝大多数版本) | 随机.md | 原文件名.md，所以需要统一一下
    # 原文件名.md
    target_md_file = None
    for md_file in md_file_list:
        if md_file.stem == stem:
            target_md_file = md_file
            return target_md_file
    # full.md
    for md_file in md_file_list:
        if md_file.name.lower() == "full.md":
            target_md_file = md_file
            break
    # 随机.md
    if not target_md_file:
        target_md_file = md_file_list[0]

    # 统一修改md文件名
    final_md_path_obj = target_md_file.rename(target_md_file.with_name(f"{stem}.md"))
    # 步骤结束 =====================================================================================

    return final_md_path_obj


@node_log("node_pdf_to_md")
def node_pdf_to_md(state: ImportGraphState) -> ImportGraphState:
    """
    节点作用：pdf转md，修改state相关的参数
    """
    add_running_task(state["task_id"], "node_pdf_to_md")

    # 校验
    pdf_path_obj, local_dir_obj = step_1_validate(state)

    # pdf2md
    md_path_obj = step_2_convert(pdf_path_obj, local_dir_obj, pdf_path_obj.stem)

    # 更新state
    state['md_path'] = str(md_path_obj)
    md_content = md_path_obj.read_text(encoding="utf-8")
    state['md_content'] = md_content

    add_done_task(state['task_id'], "node_pdf_to_md")
    return state


if __name__ == "__main__":
    # 单元测试：验证PDF转MD流程
    logger.info("===== node_pdf_to_md节点单元测试开始 =====")

    test_pdf_name = "儿童性格心理学-下篇.pdf"
    test_pdf_path = os.path.join(PROJECT_ROOT, "docs", test_pdf_name)

    # 构造测试state
    test_state = create_default_state(
        task_id="test_pdf2md_task_001",
        pdf_path=test_pdf_path,
        local_dir=os.path.join(PROJECT_ROOT, "outputs")
    )

    node_pdf_to_md(test_state)

    logger.info("===== node_pdf_to_md节点单元测试结束 =====")
