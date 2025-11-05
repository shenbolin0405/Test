import pandas as pd
import os
import glob
from datetime import datetime


def parse_excel_files(excel_pattern, output_sql_file="ne_site_mapping.sql"):
    """
    解析Excel文件，提取网元-站名映射数据并生成SQL文件
    """
    all_mappings = []

    # 获取所有匹配的Excel文件
    excel_files = glob.glob(excel_pattern)

    if not excel_files:
        print(f"未找到匹配的Excel文件: {excel_pattern}")
        return

    print(f"找到 {len(excel_files)} 个Excel文件:")
    for file in excel_files:
        print(f"  - {file}")

    # 处理每个Excel文件
    for file_path in excel_files:
        try:
            print(f"\n正在处理文件: {file_path}")

            # 读取Excel文件
            df = pd.read_excel(file_path)

            # 打印列名以便调试
            print(f"文件列名: {list(df.columns)}")

            # 查找包含网元名称和站名的列
            ne_column = None
            site_column = None
            area_column = None

            # 尝试匹配列名
            for col in df.columns:
                col_lower = str(col).lower()
                if 'name' in col_lower and '网元' not in col_lower:
                    ne_column = col
                elif '姓名' in col_lower or '站名' in col_lower or '站点' in col_lower:
                    site_column = col
                elif '区域' in col_lower:
                    area_column = col

            # 如果没找到标准列名，尝试基于位置或内容推断
            if ne_column is None or site_column is None:
                print("未找到标准列名，尝试推断...")
                # 打印前几行数据以便调试
                print("前3行数据:")
                print(df.head(3))

                # 基于常见模式推断
                for i, col in enumerate(df.columns):
                    if i == 1:  # 第二列通常是网元名称
                        ne_column = col
                    elif i == 2:  # 第三列通常是站名
                        site_column = col
                    elif i == 0:  # 第一列可能是区域
                        area_column = col

            if ne_column is None or site_column is None:
                print(f"无法确定网元名称和站名列，跳过文件: {file_path}")
                continue

            print(f"使用列 - 网元: {ne_column}, 站名: {site_column}, 区域: {area_column}")

            # 提取数据
            for index, row in df.iterrows():
                # 跳过空行
                if pd.isna(row[ne_column]) or pd.isna(row[site_column]):
                    continue

                # 创建映射记录
                mapping = {
                    'ne_name': str(row[ne_column]).strip(),
                    'site_name': str(row[site_column]).strip()
                }

                # 添加区域信息（如果有）
                if area_column and not pd.isna(row[area_column]):
                    mapping['area'] = str(row[area_column]).strip()
                else:
                    mapping['area'] = None

                all_mappings.append(mapping)

            print(f"从文件 {file_path} 提取了记录")

        except Exception as e:
            print(f"处理文件 {file_path} 时出错: {e}")
            continue

    # 去重 - 基于ne_name
    unique_mappings = {}
    duplicates = []
    for mapping in all_mappings:
        ne_name = mapping['ne_name']
        if ne_name not in unique_mappings:
            unique_mappings[ne_name] = mapping
        else:
            duplicates.append(ne_name)

    if duplicates:
        print(f"\n发现 {len(duplicates)} 个重复的网元名称，已自动去重")

    print(f"\n总共提取 {len(unique_mappings)} 条唯一的网元-站名映射记录")

    # 生成SQL文件
    generate_sql_file(list(unique_mappings.values()), output_sql_file)

    return list(unique_mappings.values())


def truncate_string(s, max_length):
    """截断字符串到指定长度"""
    if len(s) > max_length:
        return s[:max_length - 3] + "..."
    return s


def generate_sql_file(mappings, output_file):
    """
    生成MySQL结构的SQL文件
    """
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            # 写入文件头
            f.write("-- 网元-站名映射数据SQL文件\n")
            f.write(f"-- 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"-- 记录总数: {len(mappings)}\n")
            f.write("-- 注意: 此SQL文件使用统一的字符集和排序规则，以避免查询时出现字符集冲突\n")
            f.write("\n")

            # 创建表的SQL - 使用统一的字符集和排序规则
            f.write("-- 创建网元-站名映射表\n")
            f.write("CREATE TABLE IF NOT EXISTS ne_site_mapping (\n")
            f.write("    id INT AUTO_INCREMENT PRIMARY KEY,\n")
            f.write("    ne_name VARCHAR(100) NOT NULL,\n")
            f.write("    site_name VARCHAR(500) NOT NULL,\n")
            f.write("    area VARCHAR(100),\n")
            f.write("    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,\n")
            f.write("    UNIQUE KEY unique_ne_name (ne_name)\n")
            f.write(") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;\n")
            f.write("\n")

            # 插入数据的SQL
            f.write("-- 插入网元-站名映射数据\n")
            long_site_names = []

            for mapping in mappings:
                ne_name = mapping['ne_name'].replace("'", "''")
                site_name = mapping['site_name'].replace("'", "''")
                area = mapping.get('area', '')
                if area:
                    area = area.replace("'", "''")

                # 检查站名长度，如果超过500则截断并记录
                if len(site_name) > 500:
                    original_length = len(site_name)
                    site_name = truncate_string(site_name, 500)
                    long_site_names.append({
                        'ne_name': mapping['ne_name'],
                        'original_length': original_length,
                        'truncated_length': len(site_name)
                    })

                if area:
                    sql = f"INSERT INTO ne_site_mapping (ne_name, site_name, area) VALUES ('{ne_name}', '{site_name}', '{area}');\n"
                else:
                    sql = f"INSERT INTO ne_site_mapping (ne_name, site_name) VALUES ('{ne_name}', '{site_name}');\n"

                f.write(sql)

            # 如果有截断的站名，生成报告
            if long_site_names:
                f.write("\n-- 注意: 以下站名因过长被截断:\n")
                for long_name in long_site_names:
                    f.write(
                        f"-- 网元: {long_name['ne_name']}, 原长度: {long_name['original_length']}, 截断后: {long_name['truncated_length']}\n")

        print(f"SQL文件已生成: {output_file}")
        print(f"总共 {len(mappings)} 条记录")

        # 显示前几条记录预览
        print("\n前5条记录预览:")
        for i, mapping in enumerate(mappings[:5]):
            site_name_preview = truncate_string(mapping['site_name'], 50)
            print(
                f"  {i + 1}. 网元: {mapping['ne_name']}, 站名: {site_name_preview}, 区域: {mapping.get('area', 'N/A')}")

        # 如果有截断的站名，显示警告
        if long_site_names:
            print(f"\n警告: 有 {len(long_site_names)} 个站名因过长被截断")
            print("详细信息请查看生成的SQL文件末尾的注释")

    except Exception as e:
        print(f"生成SQL文件时出错: {e}")


def main():
    """
    主函数
    """
    print("=== 网元-站名映射数据SQL生成工具 ===\n")

    # Excel文件路径配置
    print("请选择Excel文件位置:")
    print("1. 当前目录下的所有Excel文件")
    print("2. 指定目录下的所有Excel文件")
    print("3. 指定具体的Excel文件")

    choice = input("请选择 (1-3): ").strip()

    if choice == "1":
        excel_pattern = "*.xlsx"
        output_file = "ne_site_mapping.sql"
    elif choice == "2":
        directory = input("请输入目录路径: ").strip()
        if not os.path.isdir(directory):
            print("目录不存在!")
            return
        excel_pattern = os.path.join(directory, "*.xlsx")
        output_file = "ne_site_mapping.sql"
    elif choice == "3":
        file_path = input("请输入Excel文件路径: ").strip()
        if not os.path.isfile(file_path):
            print("文件不存在!")
            return
        excel_pattern = file_path
        output_file = "ne_site_mapping.sql"
    else:
        print("无效选择!")
        return

    # 可选：自定义输出文件名
    custom_output = input(f"输出SQL文件名 (默认: {output_file}): ").strip()
    if custom_output:
        output_file = custom_output

    # 解析Excel文件并生成SQL
    print("\n正在解析Excel文件并生成SQL...")
    mappings = parse_excel_files(excel_pattern, output_file)

    if mappings:
        print(f"\n处理完成! SQL文件已生成: {output_file}")
    else:
        print("未能提取到任何映射数据")


if __name__ == "__main__":
    main()