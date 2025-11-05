import re
from datetime import datetime


def parse_optical_module_data(file_path, output_sql_path):
    # 读取文件内容
    with open(file_path, 'r', encoding='utf-8') as file:
        content = file.read()

    # 分割不同的网元数据块
    blocks = re.split(r'命令-----DSP SFP:;', content)[1:]  # 第一个是空字符串，所以跳过

    # 准备SQL插入语句
    insert_template = """
INSERT INTO optical_module_dynamic_info (
    ne_name, query_time, cabinet, frame, slot, port_type, port_num, presence, module_type, 
    vendor, certifier, version, transmission_mode, wavelength_nm, itu_channel, 
    transmission_rate, smf_distance, om1_distance, om2_distance, om3_distance, 
    om4_distance, temperature, voltage, current, current_max, current_min, 
    tx_power, rx_power, rx_power_max, rx_power_min, tx_power_max, tx_power_min, 
    tx_power_dbm, rx_power_dbm, rx_power_max_dbm, rx_power_min_dbm, 
    tx_power_max_dbm, tx_power_min_dbm, function_support, snr
) VALUES (
    {ne_name}, {query_time}, {cabinet}, {frame}, {slot}, {port_type}, {port_num}, {presence}, 
    {module_type}, {vendor}, {certifier}, {version}, {transmission_mode}, 
    {wavelength_nm}, {itu_channel}, {transmission_rate}, {smf_distance}, {om1_distance}, 
    {om2_distance}, {om3_distance}, {om4_distance}, {temperature}, {voltage}, {current}, 
    {current_max}, {current_min}, {tx_power}, {rx_power}, {rx_power_max}, {rx_power_min}, 
    {tx_power_max}, {tx_power_min}, {tx_power_dbm}, {rx_power_dbm}, {rx_power_max_dbm}, 
    {rx_power_min_dbm}, {tx_power_max_dbm}, {tx_power_min_dbm}, {function_support}, {snr}
);
"""

    sql_commands = []

    for block in blocks:
        # 提取网元名称和时间
        ne_match = re.search(r'网元 : (\S+)', block)
        time_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', block)

        if not ne_match or not time_match:
            continue

        ne_name = ne_match.group(1)
        time_str = time_match.group(1)

        # 查找数据表格部分
        data_start = block.find("柜号  框号  槽号")
        if data_start == -1:
            continue

        # 提取数据行
        data_lines = []
        lines = block[data_start:].split('\n')
        header_found = False

        for line in lines:
            if "柜号  框号  槽号" in line and not header_found:
                header_found = True
                continue

            if header_found and line.strip() and not line.startswith('=') and not line.startswith('('):
                # 清理行中的多余空格，但保留厂商名称中的空格
                cleaned_line = re.sub(r'\s{2,}', ' ', line.strip())
                data_lines.append(cleaned_line)

        # 处理每一行数据
        for data_line in data_lines:
            if not data_line or data_line == '--- END':
                continue

            # 使用更精确的分割方法，处理厂商名称中的空格
            # 首先分割前6个字段（柜号到在位状态）
            parts = data_line.split(' ', 6)
            if len(parts) < 7:
                continue

            first_six = parts[:6]
            rest = parts[6]

            # 继续分割剩余部分
            # 模块类型通常是一个词，但厂商名称可能包含空格
            # 先尝试找到模块类型（通常是"ESFP光口"或"NULL"）
            if rest.startswith("ESFP光口") or rest.startswith("NULL"):
                module_type_end = rest.find(' ', 1)
                if module_type_end == -1:
                    continue

                module_type = rest[:module_type_end]
                rest = rest[module_type_end + 1:]
            else:
                # 如果模块类型不是预期的值，使用更灵活的分割方法
                rest_parts = rest.split(' ', 1)
                if len(rest_parts) < 2:
                    continue
                module_type = rest_parts[0]
                rest = rest_parts[1]

            # 处理厂商名称（可能包含空格）
            # 厂商名称后面通常是认证方名称
            # 查找认证方名称的开始（通常是"华为无线"、"未知"等）
            certifier_keywords = ["华为无线", "未知", "NULL"]
            certifier_pos = -1
            for keyword in certifier_keywords:
                pos = rest.find(keyword)
                if pos != -1:
                    certifier_pos = pos
                    break

            if certifier_pos == -1:
                # 如果没有找到认证方名称，尝试其他方法
                # 假设厂商名称最多包含3个单词
                rest_parts = rest.split(' ', 3)
                if len(rest_parts) < 4:
                    continue

                vendor = ' '.join(rest_parts[:2]) if len(rest_parts[0] + rest_parts[1]) < 15 else rest_parts[0]
                certifier = rest_parts[2] if len(rest_parts) > 2 else "NULL"
                version = rest_parts[3] if len(rest_parts) > 3 else "NULL"

                # 重新构建剩余部分
                rest = ' '.join(rest_parts[3:]) if len(rest_parts) > 3 else ""
            else:
                # 提取厂商名称和认证方名称
                vendor = rest[:certifier_pos].strip()
                rest = rest[certifier_pos:]

                # 分割认证方名称和后续字段
                rest_parts = rest.split(' ', 2)
                certifier = rest_parts[0]
                version = rest_parts[1] if len(rest_parts) > 1 else "NULL"
                rest = rest_parts[2] if len(rest_parts) > 2 else ""

            # 处理剩余字段（这些字段通常不包含空格，除了最后的"信噪比功能:不支持"）
            # 使用正则表达式分割剩余部分，保留NULL值
            remaining_fields = []
            for field in re.split(r'\s+', rest):
                if field == '':
                    continue
                if field == 'NULL':
                    remaining_fields.append('NULL')
                else:
                    remaining_fields.append(field)

            # 确保有足够的字段
            if len(remaining_fields) < 31:
                # 如果字段不足，用NULL填充
                remaining_fields.extend(['NULL'] * (31 - len(remaining_fields)))

            # 特别处理功能是否支持字段
            function_support = "NULL"
            snr = "NULL"

            # 查找功能是否支持字段（通常包含"信噪比功能:"）
            for i, field in enumerate(remaining_fields):
                if "信噪比功能:" in field:
                    function_support = field
                    # 如果后面还有字段，可能是SNR值
                    if i + 1 < len(remaining_fields):
                        snr = remaining_fields[i + 1]
                    # 移除这些字段，避免重复处理
                    remaining_fields = remaining_fields[:i] + remaining_fields[i + 2:]
                    break

            # 如果没找到功能是否支持字段，尝试从最后几个字段中查找
            if function_support == "NULL" and len(remaining_fields) >= 2:
                # 检查最后两个字段
                if "信噪比功能:" in remaining_fields[-2]:
                    function_support = remaining_fields[-2]
                    snr = remaining_fields[-1]
                    remaining_fields = remaining_fields[:-2]
                elif "信噪比功能:" in remaining_fields[-1]:
                    function_support = remaining_fields[-1]
                    remaining_fields = remaining_fields[:-1]

            # 提取所有字段
            cabinet, frame, slot, port_type, port_num, presence = first_six
            transmission_mode = remaining_fields[0] if len(remaining_fields) > 0 else "NULL"
            wavelength_nm = remaining_fields[1] if len(remaining_fields) > 1 else "NULL"  # 改为更明确的英文列名
            itu_channel = remaining_fields[2] if len(remaining_fields) > 2 else "NULL"
            transmission_rate = remaining_fields[3] if len(remaining_fields) > 3 else "NULL"
            smf_distance = remaining_fields[4] if len(remaining_fields) > 4 else "NULL"
            om1_distance = remaining_fields[5] if len(remaining_fields) > 5 else "NULL"
            om2_distance = remaining_fields[6] if len(remaining_fields) > 6 else "NULL"
            om3_distance = remaining_fields[7] if len(remaining_fields) > 7 else "NULL"
            om4_distance = remaining_fields[8] if len(remaining_fields) > 8 else "NULL"
            temperature = remaining_fields[9] if len(remaining_fields) > 9 else "NULL"
            voltage = remaining_fields[10] if len(remaining_fields) > 10 else "NULL"
            current = remaining_fields[11] if len(remaining_fields) > 11 else "NULL"
            current_max = remaining_fields[12] if len(remaining_fields) > 12 else "NULL"
            current_min = remaining_fields[13] if len(remaining_fields) > 13 else "NULL"
            tx_power = remaining_fields[14] if len(remaining_fields) > 14 else "NULL"
            rx_power = remaining_fields[15] if len(remaining_fields) > 15 else "NULL"
            rx_power_max = remaining_fields[16] if len(remaining_fields) > 16 else "NULL"
            rx_power_min = remaining_fields[17] if len(remaining_fields) > 17 else "NULL"
            tx_power_max = remaining_fields[18] if len(remaining_fields) > 18 else "NULL"
            tx_power_min = remaining_fields[19] if len(remaining_fields) > 19 else "NULL"
            tx_power_dbm = remaining_fields[20] if len(remaining_fields) > 20 else "NULL"
            rx_power_dbm = remaining_fields[21] if len(remaining_fields) > 21 else "NULL"
            rx_power_max_dbm = remaining_fields[22] if len(remaining_fields) > 22 else "NULL"
            rx_power_min_dbm = remaining_fields[23] if len(remaining_fields) > 23 else "NULL"
            tx_power_max_dbm = remaining_fields[24] if len(remaining_fields) > 24 else "NULL"
            tx_power_min_dbm = remaining_fields[25] if len(remaining_fields) > 25 else "NULL"

            # 如果功能是否支持和SNR还没有被提取，尝试从剩余字段中提取
            if function_support == "NULL" and len(remaining_fields) > 26:
                function_support = remaining_fields[26] if len(remaining_fields) > 26 else "NULL"
                snr = remaining_fields[27] if len(remaining_fields) > 27 else "NULL"

            # 处理NULL值，确保真正的NULL值不会被加上引号
            def format_field(value, is_string=True):
                if value == "NULL" or value == "":
                    return "NULL"
                elif is_string:
                    return "'{}'".format(value.replace("'", "''"))
                else:
                    return value

            # 生成SQL插入语句
            sql_command = insert_template.format(
                ne_name=format_field(ne_name),
                query_time=format_field(time_str),
                cabinet=format_field(cabinet, False),
                frame=format_field(frame, False),
                slot=format_field(slot, False),
                port_type=format_field(port_type),
                port_num=format_field(port_num, False),
                presence=format_field(presence),
                module_type=format_field(module_type),
                vendor=format_field(vendor),
                certifier=format_field(certifier),
                version=format_field(version),
                transmission_mode=format_field(transmission_mode),
                wavelength_nm=format_field(wavelength_nm, False),  # 改为更明确的英文列名
                itu_channel=format_field(itu_channel),
                transmission_rate=format_field(transmission_rate, False),
                smf_distance=format_field(smf_distance, False),
                om1_distance=format_field(om1_distance, False),
                om2_distance=format_field(om2_distance, False),
                om3_distance=format_field(om3_distance, False),
                om4_distance=format_field(om4_distance, False),
                temperature=format_field(temperature, False),
                voltage=format_field(voltage, False),
                current=format_field(current, False),
                current_max=format_field(current_max, False),
                current_min=format_field(current_min, False),
                tx_power=format_field(tx_power, False),
                rx_power=format_field(rx_power, False),
                rx_power_max=format_field(rx_power_max, False),
                rx_power_min=format_field(rx_power_min, False),
                tx_power_max=format_field(tx_power_max, False),
                tx_power_min=format_field(tx_power_min, False),
                tx_power_dbm=format_field(tx_power_dbm, False),
                rx_power_dbm=format_field(rx_power_dbm, False),
                rx_power_max_dbm=format_field(rx_power_max_dbm, False),
                rx_power_min_dbm=format_field(rx_power_min_dbm, False),
                tx_power_max_dbm=format_field(tx_power_max_dbm, False),
                tx_power_min_dbm=format_field(tx_power_min_dbm, False),
                function_support=format_field(function_support),
                snr=format_field(snr, False)
            )

            sql_commands.append(sql_command)

    # 写入SQL文件
    with open(output_sql_path, 'w', encoding='utf-8') as sql_file:
        # 写入表创建语句（MySQL兼容）
        sql_file.write("""
CREATE TABLE IF NOT EXISTS optical_module_dynamic_info (
    id INT PRIMARY KEY AUTO_INCREMENT,
    ne_name VARCHAR(255) COMMENT '网元',
    query_time DATETIME COMMENT '时间',
    cabinet INT COMMENT '柜号',
    frame INT COMMENT '框号',
    slot INT COMMENT '槽号',
    port_type VARCHAR(50) COMMENT '端口类型',
    port_num INT COMMENT '端口号',
    presence VARCHAR(20) COMMENT '在位状态',
    module_type VARCHAR(50) COMMENT '模块类型',
    vendor VARCHAR(100) COMMENT '厂商名称',
    certifier VARCHAR(100) COMMENT '认证方名称',
    version VARCHAR(50) COMMENT '版本号',
    transmission_mode VARCHAR(50) COMMENT '传输模式',
    wavelength_nm INT COMMENT '波长(0.01纳米)',  -- 改为更明确的英文列名，添加中文注释
    itu_channel VARCHAR(50) COMMENT 'ITU通道号',
    transmission_rate INT COMMENT '传输码速率',
    smf_distance INT COMMENT '单模光纤的传输距离(100米)',
    om1_distance INT COMMENT 'OM1多模光纤的传输距离(10米)',
    om2_distance INT COMMENT 'OM2多模光纤的传输距离(10米)',
    om3_distance INT COMMENT 'OM3多模光纤的传输距离(10米)',
    om4_distance INT COMMENT 'OM4多模光纤的传输距离(10米)',
    temperature INT COMMENT '温度(0.1℃)',
    voltage INT COMMENT '电压(100微伏)',
    current INT COMMENT '电流(2微安培)',
    current_max INT COMMENT '电流上限(2微安培)',
    current_min INT COMMENT '电流下限(2微安培)',
    tx_power INT COMMENT '发送光功率(0.1微瓦)',
    rx_power INT COMMENT '接收光功率(0.1微瓦)',
    rx_power_max INT COMMENT '接收功率上限(0.1微瓦)',
    rx_power_min INT COMMENT '接收功率下限(0.1微瓦)',
    tx_power_max INT COMMENT '发送功率上限(0.1微瓦)',
    tx_power_min INT COMMENT '发送功率下限(0.1微瓦)',
    tx_power_dbm INT COMMENT '发送光功率(0.01dBm)',
    rx_power_dbm INT COMMENT '接收光功率(0.01dBm)',
    rx_power_max_dbm INT COMMENT '接收功率上限(0.01dBm)',
    rx_power_min_dbm INT COMMENT '接收功率下限(0.01dBm)',
    tx_power_max_dbm INT COMMENT '发送功率上限(0.01dBm)',
    tx_power_min_dbm INT COMMENT '发送功率下限(0.01dBm)',
    function_support VARCHAR(100) COMMENT '功能是否支持',
    snr INT COMMENT '信噪比(0.1dB)'
);
\n""")

        # 写入所有插入语句
        for cmd in sql_commands:
            sql_file.write(cmd + "\n")

    print(f"SQL文件已生成: {output_sql_path}")
    print(f"共处理 {len(sql_commands)} 条记录")


# 使用示例
if __name__ == "__main__":
    input_file = "MML任务结果_查询-光模块动态信息周期查询243_20250902_101828.txt"
    output_file = "sfp_data243.sql"
    parse_optical_module_data(input_file, output_file)