import os
import re
import base64
import mimetypes
from pathlib import Path
from typing import Dict, List, Tuple
from minio.deleteobjects import DeleteObject
from langchain_core.output_parsers import StrOutputParser
from langchain.messages import HumanMessage

from app.lm.llm import get_llm_client
from app.conf.llm_config import lm_config
from app.utils.rate_limit_utils import apply_api_rate_limit
from app.utils.load_prompt_utils import load_prompt
from app.conf.minio_config import minio_config
from app.clients.minio_client import get_minio_client
from app.utils.logger import logger, node_log, step_log
from app.import_process.agent.state import ImportGraphState
from app.utils.task_utils import add_running_task, add_done_task

# MinIO支持的图片格式集合
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}


def is_supported_image(filename: str) -> bool:
    """
    判断文件是否为MinIO支持的图片格式
    :param filename: 文件名（含后缀）
    :return: 支持返回True，否则False
    """
    return os.path.splitext(filename)[1].lower() in IMAGE_EXTENSIONS


@step_log("step_1_validate")
def step_1_validate(state) -> Tuple[str, Path, Path]:
    md_content = state['md_content']
    md_path = state['md_path']

    if not md_path:
        logger.error(f"state[md_path]为空！")
        raise ValueError("state[md_path]为空！")
    md_path_obj = Path(md_path)

    if not md_content:
        logger.warning("state[md_path]为空,从md_path读取")
        state["md_content"] = md_path_obj.read_text(encoding="utf-8")

    # 4. 图片文件夹
    md_images_dir_obj = md_path_obj.parent / "images"
    return state["md_content"], md_path_obj, md_images_dir_obj


@step_log("step_2_get_image_context")
def step_2_get_image_context(md_content, md_images_dir_obj) -> List[Tuple[str, str, Tuple[str, str]]]:
    images_context_list = []

    for image_path_obj in md_images_dir_obj.iterdir():
        image_name = image_path_obj.name
        if not is_supported_image(image_name):
            continue

        rep = re.compile(r"\!\[.*?\]\(.*?" + re.escape(image_name) + ".*?\)")
        match_obj = rep.search(md_content)
        if not match_obj:
            continue

        # 处理图片相连
        start, end = match_obj.span()
        rep = re.compile(r'!\[.*?\]\(.*?\)')

        pre_context = md_content[max(start - 100, 0):start]
        if rep.search(pre_context):
            pre_context = None

        pos_context = md_content[end:min(end + 100, len(md_content))]
        if rep.search(pos_context):
            pos_context = None

        images_context_list.append((image_name, str(image_path_obj), (pre_context, pos_context)))
    return images_context_list


@step_log("step_3_get_image_description")
def step_3_get_image_description(image_context_list, stem) -> Dict[str, str]:
    images_description_dict = {}

    for image_name, image_path_str, image_context in image_context_list:
        # 限制轮询频率
        apply_api_rate_limit()

        # 准备给模型的图片数据
        image_path_obj = Path(image_path_str)
        image_data = base64.b64encode(image_path_obj.read_bytes()).decode(encoding="utf-8")
        # 准备给模型的提示词
        prompt = load_prompt("image_description", md_file_name=stem, image_content=image_context)
        # 拼接HumanMessage
        message = HumanMessage(
            content=[
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{mimetypes.guess_type(image_name)[0]};base64,{image_data}"
                    },
                },
                {"type": "text", "text": prompt},
            ]
        )

        vl_model = get_llm_client(lm_config.vl_model)
        chains = vl_model | StrOutputParser()
        image_description = chains.invoke([message])

        images_description_dict[image_name] = image_description
    return images_description_dict


@step_log("step_4_upload_and_replace")
def step_4_upload_and_replace(images_context_list, images_description_dict, md_content, stem) -> str:
    minio_client = get_minio_client()

    # 插入图片前先清空文件夹
    # 开始 ===================================================================
    object_list = minio_client.list_objects(
        bucket_name=minio_config.bucket_name,
        # 前缀
        prefix=f"{minio_config.img_dir}/{stem}/",
        # 递归
        recursive=True
    )
    delete_object_list = [DeleteObject(obj.object_name) for obj in object_list]

    errors = minio_client.remove_objects(
        bucket_name=minio_config.bucket_name,
        delete_object_list=delete_object_list
    )
    # ↓ 以下代码必须添加，因为删除操作底层是懒执行，不添加以下代码不会执行删除
    for error in errors:
        logger.warning(f"MinIO：{minio_config.bucket_name}/{minio_config.minio_img_dir}/{stem}  删除文件失败，"
                       f"失败原因:{error}")
    # 结束 ===================================================================

    images_info = {}  # 存图片minio地址和图片描述
    for image_name, image_path_str, _ in images_context_list:
        try:
            minio_client.fput_object(  # put_object得转化为字节
                bucket_name=minio_config.bucket_name,
                object_name=f"/{minio_config.img_dir}/{stem}/{image_name}",
                file_path=image_path_str,
                content_type=mimetypes.guess_type(image_name)[0],
            )

            # 拼接图片的minio地址
            image_minio_url = (
                f"http://{minio_config.endpoint}/{minio_config.bucket_name}/{minio_config.img_dir}/{stem}/{image_name}")
            images_info[image_name] = (image_minio_url, images_description_dict[image_name])

        except Exception as e:
            logger.warning(f"图片：{image_name} 上传失败，继续上传下一张，{e}")
            continue

    for image_name, (image_minio_url, image_description) in images_info.items():
        rep = re.compile(r"\!\[.*?\]\(.*?" + re.escape(image_name) + ".*?\)")
        # 替换方案：
        # 第一种方案：替换进去的字符串也可能出现被正则识别的元字符，会有问题
        # md_content =  rep.sub(f"![{image_description}]({image_minio_url})",md_content)
        # 第二种方案：使用lambda表达式处理，正则就不会识别
        md_content = rep.sub(lambda _: f"![{image_description}]({image_minio_url})", md_content)

    return md_content


@step_log("step_5_backup_md")
def step_5_backup_md(md_content, md_path_obj) -> str:
    md_path_obj = md_path_obj.with_name(f"{md_path_obj.stem}_new.md")  # 注意 只替换最后一级路径组件的名称
    md_path_obj.write_text(md_content, encoding="utf-8")

    return str(md_path_obj)


@node_log("node_md_img")
def node_md_img(state: ImportGraphState) -> ImportGraphState:
    """
    节点: 图片处理：md中图片转为地址+描述
    """
    add_running_task(state['task_id'], "node_md_img")

    # 校验
    md_content, md_path_obj, md_images_dir_obj = step_1_validate(state)

    # md中没有图片的话，直接return
    if not md_images_dir_obj.exists() or len(list(md_images_dir_obj.iterdir())) == 0:
        logger.warning(f"md中没有图片，跳过node_md_img节点")
        return state

    # 获取图片上下文信息
    images_context_list = step_2_get_image_context(md_content, md_images_dir_obj)

    # 根据图片上下文生成图片描述（使用模型）
    images_description_dict = step_3_get_image_description(images_context_list, md_path_obj.stem)

    # 图片上传minio，markdown中图片替换为图片minio地址+图片描述
    md_content = step_4_upload_and_replace(images_context_list, images_description_dict, md_content,
                                           md_path_obj.stem)

    # 备份替换后的md
    md_path_str = step_5_backup_md(md_content, md_path_obj)

    # 更新state
    state['md_content'] = md_content
    state['md_path'] = md_path_str

    add_done_task(state['task_id'], "node_md_img")
    return state


if __name__ == "__main__":
    from app.utils.path_utils import PROJECT_ROOT

    logger.info("开始本地测试 - MD图片处理全流程")
    # 测试MD文件路径（需手动将测试文件放入对应目录）
    test_md_name = os.path.join("儿童性格心理学-上篇.md")
    test_md_path = os.path.join(PROJECT_ROOT, r"outputs\儿童性格心理学-上篇", test_md_name)

    # 校验测试文件是否存在
    if not os.path.exists(test_md_path):
        logger.error(f"本地测试 - 测试文件不存在：{test_md_path}")
        logger.info("请检查文件路径，或手动将测试MD文件放入项目根目录的outputs目录下")
    else:
        test_state = {
            "md_path": test_md_path,
            "task_id": "test_task_123456",
            "md_content": ""
        }

        # 执行核心处理流程
        result_state = node_md_img(test_state)
        logger.info(f"本地测试完成 - 处理结果状态：{result_state}")
