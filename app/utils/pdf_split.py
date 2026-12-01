import os
from PyPDF2 import PdfReader, PdfWriter


def split_pdf_by_pages(input_pdf, pages_per_split, output_dir="."):
    """
    将PDF文件按固定页数拆分

    参数:
        input_pdf: 输入的PDF文件路径
        pages_per_split: 每个拆分文件的页数
        output_dir: 输出目录（默认为当前目录）
    """
    # 创建输出目录（如果不存在）
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # 读取PDF文件
    reader = PdfReader(input_pdf)
    total_pages = len(reader.pages)

    # 计算需要拆分成几个文件
    num_splits = (total_pages + pages_per_split - 1) // pages_per_split

    # 获取原文件名（不含扩展名）
    base_name = os.path.splitext(os.path.basename(input_pdf))[0]

    for i in range(num_splits):
        writer = PdfWriter()

        # 计算当前拆分的页码范围
        start_page = i * pages_per_split
        end_page = min((i + 1) * pages_per_split, total_pages)

        # 添加页面到新PDF
        for page_num in range(start_page, end_page):
            writer.add_page(reader.pages[page_num])

        # 生成输出文件名
        output_filename = f"{base_name}_part_{i + 1}_{start_page + 1}-{end_page}.pdf"
        output_path = os.path.join(output_dir, output_filename)

        # 保存拆分后的PDF
        with open(output_path, "wb") as output_file:
            writer.write(output_file)

        print(f"已创建: {output_filename} (第{start_page + 1}-{end_page}页)")

    print(f"\n拆分完成！共生成 {num_splits} 个文件")


# 使用示例
if __name__ == "__main__":
    # 示例：将document.pdf每5页拆分成一个文件
    input_pdf = r"D:\dev\mydoc\ai\第18阶段_掌柜智库实战\1.资料\育儿\数据\pdf\儿童性格心理学.pdf"  # 输入文件路径
    pages_per_split = 100  # 每个文件包含的页数
    output_dir = r'D:\dev\mydoc\ai\第18阶段_掌柜智库实战\1.资料\育儿\数据\pdf'
    split_pdf_by_pages(input_pdf, pages_per_split, output_dir=output_dir)