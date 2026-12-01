import os
import glob


def merge_md_files(input_dir, output_file="merged.md", add_separator=True, separator="\n\n---\n\n"):
    """
    将指定目录下的所有Markdown文件合并为一个文件

    参数:
        input_dir: 输入目录路径（包含md文件）
        output_file: 输出文件路径（默认merged.md）
        add_separator: 是否添加文件分隔符（默认True）
        separator: 分隔符内容（默认"---"）
    """
    # 获取所有md文件（按文件名排序）
    md_files = sorted(glob.glob(os.path.join(input_dir, "*.md")))

    if not md_files:
        print(f"在 {input_dir} 中没有找到Markdown文件")
        return

    print(f"找到 {len(md_files)} 个Markdown文件")

    with open(output_file, 'w', encoding='utf-8') as outfile:
        for i, file_path in enumerate(md_files):
            # # 获取文件名（不含扩展名）作为标题
            # filename = os.path.basename(file_path)
            # file_title = os.path.splitext(filename)[0]
            #
            # # 写入文件标题
            # outfile.write(f"# {file_title}\n\n")

            # 写入文件内容
            with open(file_path, 'r', encoding='utf-8') as infile:
                content = infile.read()
                outfile.write(content)

            # 添加分隔符（除了最后一个文件）
            if add_separator and i < len(md_files) - 1:
                outfile.write(separator)

            # print(f"已合并: {filename}")

    print(f"\n合并完成！输出文件: {output_file}")


# 使用示例
if __name__ == "__main__":
    input_dir = r"D:\dev\mydoc\ai\第18阶段_掌柜智库实战\1.资料\育儿\数据\md"  # 输入文件路径
    output_file = r"D:\dev\mydoc\ai\第18阶段_掌柜智库实战\1.资料\育儿\数据\md\merged.md"
    merge_md_files(input_dir, output_file)
