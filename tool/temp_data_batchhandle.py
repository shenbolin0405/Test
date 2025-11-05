import re
import csv
import os
import glob
from datetime import datetime


def parse_temperature_file(file_path, output_format='sql'):
    """
    解析板卡温度文件，提取数据并生成SQL或CSV输出

    参数:
        file_path: 输入文件路径
        output_format: 输出格式 ('sql' 或 'csv')
    """

    # 准备数据存储
    all_records = []

    # 读取文件内容
    with open(file_path, 'r', encoding='utf-8') as file:
        content = file.read()

    # 尝试不同的分割方式
    # 方法1: 使用"命令-----DSP BRDTEMP:;"作为分隔符
    blocks = re.split(r'命令-----DSP BRDTEMP:;', content)

    print(f"在文件 {file_path} 中找到 {len(blocks)} 个块")

    for i, block in enumerate(blocks):
        if i == 0:  # 第一个块可能是文件头，跳过
            continue

        # 打印前几个块的内容以便调试
        if i < 3:
            print(f"块 {i} 内容前100字符: {block[:100]}")

        # 尝试提取板卡ID
        board_id_match = re.search(r'网元 : (\w+)', block)
        if not board_id_match:
            print(f"块 {i} 未找到板卡ID")
            continue

        board_id = board_id_match.group(1)

        # 尝试提取时间戳
        timestamp_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', block)
        if timestamp_match:
            try:
                timestamp = datetime.strptime(timestamp_match.group(1), '%Y-%m-%d %H:%M:%S')
            except ValueError:
                timestamp = None
        else:
            timestamp = None

        # 查找数据表格部分
        data_start = block.find('查询单板温度')
        if data_start == -1:
            print(f"块 {i} 未找到数据表头")
            continue

        data_section = block[data_start:]

        # 查找表格结束位置
        data_end = data_section.find('---    END')
        if data_end != -1:
            data_section = data_section[:data_end]

        # 分割行
        lines = data_section.split('\n')

        # 跳过表头行
        in_data_section = False
        data_lines = []

        for line in lines:
            if '------------' in line:
                in_data_section = True
                continue
            if in_data_section:
                # 跳过空行和统计行
                if not line.strip() or line.startswith('(') or '结果个数' in line:
                    continue
                data_lines.append(line)

        # 解析数据行
        for line in data_lines:
            # 匹配格式: 数字 数字 数字 数字 (数字或NULL)
            match = re.search(r'(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+|NULL)', line)
            if match:
                try:
                    # 第一个数字 -> cabinet_no (机柜号)
                    # 第二个数字 -> frame_no (机框号)
                    # 第三个数字 -> slot_no (槽位号)
                    # 第四个数字 -> board_temp (板卡温度)
                    # 第五个数字 -> amplifier_temp (放大器温度)
                    cabinet_no = int(match.group(1))
                    frame_no = int(match.group(2))
                    slot_no = int(match.group(3))
                    board_temp = int(match.group(4))
                    amplifier_temp = match.group(5)

                    if amplifier_temp == 'NULL':
                        amplifier_temp = None
                    else:
                        amplifier_temp = int(amplifier_temp)

                    all_records.append({
                        'net_name': board_id,  # 使用板卡ID作为网络名称
                        'query_time': timestamp,
                        'cabinet_no': cabinet_no,
                        'frame_no': frame_no,
                        'slot_no': slot_no,
                        'board_temp': board_temp,
                        'amplifier_temp': amplifier_temp
                    })
                except ValueError as e:
                    print(f"解析行时出错: {line}, 错误: {e}")
            else:
                print(f"无法解析行: {line}")

    # 根据选择的输出格式生成输出
    if output_format.lower() == 'sql':
        # 使用输入文件名生成输出文件名
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        output_file = f"{base_name}.sql"
        generate_sql_output(all_records, output_file)
    else:
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        output_file = f"{base_name}.csv"
        generate_csv_output(all_records, output_file)

    print(f"解析完成，共提取 {len(all_records)} 条记录，输出到 {output_file}")


def generate_sql_output(records, output_file):
    """生成SQL插入语句"""
    with open(output_file, 'w', encoding='utf-8') as sql_file:
        sql_file.write("CREATE TABLE IF NOT EXISTS temperature_data (\n")
        sql_file.write("    id INT AUTO_INCREMENT PRIMARY KEY,\n")
        sql_file.write("    net_name VARCHAR(20),\n")
        sql_file.write("    query_time DATETIME,\n")
        sql_file.write("    cabinet_no INT,\n")
        sql_file.write("    frame_no INT,\n")
        sql_file.write("    slot_no INT,\n")
        sql_file.write("    board_temp INT,\n")
        sql_file.write("    amplifier_temp INT,\n")
        sql_file.write("    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP\n")
        sql_file.write(");\n\n")

        for record in records:
            timestamp_str = f"'{record['query_time'].strftime('%Y-%m-%d %H:%M:%S')}'" if record[
                'query_time'] else 'NULL'
            amplifier_temp_str = str(record['amplifier_temp']) if record['amplifier_temp'] is not None else 'NULL'

            sql = f"INSERT INTO temperature_data (net_name, query_time, cabinet_no, frame_no, slot_no, board_temp, amplifier_temp) VALUES ("
            sql += f"'{record['net_name']}', {timestamp_str}, {record['cabinet_no']}, {record['frame_no']}, {record['slot_no']}, "
            sql += f"{record['board_temp']}, {amplifier_temp_str});\n"

            sql_file.write(sql)


def generate_csv_output(records, output_file):
    """生成CSV文件"""
    with open(output_file, 'w', newline='', encoding='utf-8') as csv_file:
        fieldnames = ['net_name', 'query_time', 'cabinet_no', 'frame_no', 'slot_no', 'board_temp', 'amplifier_temp']
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)

        writer.writeheader()
        for record in records:
            csv_record = record.copy()
            csv_record['query_time'] = csv_record['query_time'].strftime('%Y-%m-%d %H:%M:%S') if csv_record[
                'query_time'] else ''
            writer.writerow(csv_record)


def batch_process_temperature_files(file_pattern, output_format='sql'):
    """
    批量处理温度文件

    参数:
        file_pattern: 文件匹配模式，例如 "*.txt" 或 "MML任务结果_查询单板温度*.txt"
        output_format: 输出格式 ('sql' 或 'csv')
    """
    # 获取匹配的文件列表
    files = glob.glob(file_pattern)

    if not files:
        print(f"未找到匹配的文件: {file_pattern}")
        return

    print(f"找到 {len(files)} 个文件需要处理:")
    for file in files:
        print(f"  - {file}")

    # 处理每个文件
    for file_path in files:
        print(f"\n正在处理文件: {file_path}")
        try:
            parse_temperature_file(file_path, output_format)
        except Exception as e:
            print(f"处理文件 {file_path} 时出错: {e}")


if __name__ == "__main__":

    if __name__ == "__main__":
        # 指定输入目录（绝对路径）
        input_directory = r"F:\联通\多温度文件"

        # 指定输出目录（绝对路径）
        output_directory = r"F:\联通\温度SQL输出"

        # 构建完整的文件模式
        file_pattern = os.path.join(input_directory, "*.txt")

        # 批量处理文件
        batch_process_temperature_files(file_pattern, output_format='sql')