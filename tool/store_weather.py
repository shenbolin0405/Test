import pandas as pd
import numpy as np
from datetime import datetime
import os


def excel_to_mysql_sql(excel_file_path, sql_file_path, table_name="weather_data"):
    """
    将 Excel 文件转换为 MySQL 格式的 SQL 文件

    参数:
    excel_file_path: Excel 文件路径
    sql_file_path: 输出的 SQL 文件路径
    table_name: 数据库表名，默认为 "weather_data"
    """
    try:
        # 读取 Excel 文件
        df = pd.read_excel(excel_file_path)
        print(f"成功读取 Excel 文件: {excel_file_path}")
        print(f"数据形状: {df.shape}")

        # 显示前几行数据以供检查
        print("\nExcel 数据预览:")
        print(df.head())

        # 创建 SQL 文件并写入表结构
        with open(sql_file_path, 'w', encoding='utf-8') as sql_file:
            # 写入 SQL 文件头部注释
            sql_file.write(f"-- 天气数据 SQL 文件\n")
            sql_file.write(f"-- 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            sql_file.write(f"-- 数据来源: {excel_file_path}\n\n")

            # 写入创建表的 SQL 语句
            sql_file.write(f"CREATE TABLE IF NOT EXISTS {table_name} (\n")
            sql_file.write("    id INT AUTO_INCREMENT PRIMARY KEY,\n")
            sql_file.write("    date DATE NOT NULL,\n")
            sql_file.write("    weather_condition VARCHAR(50),\n")
            sql_file.write("    max_temperature FLOAT,\n")
            sql_file.write("    min_temperature FLOAT,\n")
            sql_file.write("    humidity INT,\n")
            sql_file.write("    wind_speed FLOAT,\n")
            sql_file.write("    wind_direction_degrees FLOAT,\n")
            sql_file.write("    wind_direction VARCHAR(20),\n")
            sql_file.write("    precipitation FLOAT,\n")
            sql_file.write("    weather_code INT,\n")
            sql_file.write("    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,\n")
            sql_file.write("    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,\n")
            sql_file.write("    UNIQUE KEY unique_date (date)\n")
            sql_file.write(") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;\n\n")

            # 写入插入数据的 SQL 语句
            sql_file.write(f"-- 插入数据到 {table_name} 表\n")
            sql_file.write(
                f"INSERT INTO {table_name} (date, weather_condition, max_temperature, min_temperature, humidity, wind_speed, wind_direction_degrees, wind_direction, precipitation, weather_code)\n")
            sql_file.write("VALUES\n")

            # 处理每一行数据
            values_list = []
            for index, row in df.iterrows():
                # 处理日期格式
                date_str = f"'{row['日期']}'" if pd.notna(row['日期']) else 'NULL'

                # 处理字符串类型的字段
                weather_condition = f"'{row['天气状况'].replace("'", "''")}'" if pd.notna(row['天气状况']) else 'NULL'
                wind_direction = f"'{row['风向'].replace("'", "''")}'" if pd.notna(row['风向']) else 'NULL'

                # 处理数值类型的字段
                max_temp = row['最高温度(°C)'] if pd.notna(row['最高温度(°C)']) else 'NULL'
                min_temp = row['最低温度(°C)'] if pd.notna(row['最低温度(°C)']) else 'NULL'
                humidity = row['湿度(%)'] if pd.notna(row['湿度(%)']) else 'NULL'
                wind_speed_val = row['风速(km/h)'] if pd.notna(row['风速(km/h)']) else 'NULL'
                wind_dir_deg = row['风向(度)'] if pd.notna(row['风向(度)']) else 'NULL'
                precip = row['降水量(mm)'] if pd.notna(row['降水量(mm)']) else 'NULL'
                weather_code = row['天气代码'] if pd.notna(row['天气代码']) else 'NULL'

                # 构建 VALUES 部分
                values_str = f"({date_str}, {weather_condition}, {max_temp}, {min_temp}, {humidity}, {wind_speed_val}, {wind_dir_deg}, {wind_direction}, {precip}, {weather_code})"
                values_list.append(values_str)

            # 写入 VALUES 部分，每10条记录一组
            for i in range(0, len(values_list), 10):
                batch = values_list[i:i + 10]
                sql_file.write(",\n".join(batch))
                if i + 10 < len(values_list):
                    sql_file.write(",\n")
                else:
                    sql_file.write(";\n\n")

            # 添加 ON DUPLICATE KEY UPDATE 语句，避免重复插入
            sql_file.write(f"-- 更新重复键的数据\n")
            sql_file.write(f"/*\n")
            sql_file.write(f"如果表中已有相同日期的数据，可以使用以下语句更新：\n")
            sql_file.write(
                f"INSERT INTO {table_name} (date, weather_condition, max_temperature, min_temperature, humidity, wind_speed, wind_direction_degrees, wind_direction, precipitation, weather_code)\n")
            sql_file.write("VALUES\n")
            sql_file.write("-- 这里插入VALUES部分\n")
            sql_file.write("ON DUPLICATE KEY UPDATE\n")
            sql_file.write("    weather_condition = VALUES(weather_condition),\n")
            sql_file.write("    max_temperature = VALUES(max_temperature),\n")
            sql_file.write("    min_temperature = VALUES(min_temperature),\n")
            sql_file.write("    humidity = VALUES(humidity),\n")
            sql_file.write("    wind_speed = VALUES(wind_speed),\n")
            sql_file.write("    wind_direction_degrees = VALUES(wind_direction_degrees),\n")
            sql_file.write("    wind_direction = VALUES(wind_direction),\n")
            sql_file.write("    precipitation = VALUES(precipitation),\n")
            sql_file.write("    weather_code = VALUES(weather_code),\n")
            sql_file.write("    updated_at = CURRENT_TIMESTAMP;\n")
            sql_file.write(f"*/\n")

            # 添加一些有用的查询示例
            sql_file.write(f"-- 有用的查询示例\n")
            sql_file.write(f"-- 1. 查询所有数据\n")
            sql_file.write(f"-- SELECT * FROM {table_name} ORDER BY date;\n\n")

            sql_file.write(f"-- 2. 查询特定日期范围内的数据\n")
            sql_file.write(
                f"-- SELECT * FROM {table_name} WHERE date BETWEEN '2025-01-01' AND '2025-01-31' ORDER BY date;\n\n")

            sql_file.write(f"-- 3. 查询最高温度超过30度的天数\n")
            sql_file.write(f"-- SELECT COUNT(*) AS hot_days FROM {table_name} WHERE max_temperature > 30;\n\n")

            sql_file.write(f"-- 4. 按月统计平均温度和总降水量\n")
            sql_file.write(f"-- SELECT \n")
            sql_file.write(f"--     YEAR(date) AS year, \n")
            sql_file.write(f"--     MONTH(date) AS month, \n")
            sql_file.write(f"--     AVG(max_temperature) AS avg_max_temp,\n")
            sql_file.write(f"--     AVG(min_temperature) AS avg_min_temp,\n")
            sql_file.write(f"--     SUM(precipitation) AS total_precip\n")
            sql_file.write(f"-- FROM {table_name} \n")
            sql_file.write(f"-- GROUP BY YEAR(date), MONTH(date)\n")
            sql_file.write(f"-- ORDER BY year, month;\n")

        print(f"SQL 文件已生成: {sql_file_path}")
        print(f"共处理 {len(df)} 条记录")

    except Exception as e:
        print(f"处理过程中出错: {e}")
        raise


def main():
    # 配置参数
    excel_file_path = "F:/联通/AIDataUnicom-main/tool/郑州天气数据_20250801_20250913.xlsx"  # Excel 文件路径
    sql_file_path = "weather_data.sql"  # 输出的 SQL 文件路径
    table_name = "weather_data"  # 数据库表名

    # 检查 Excel 文件是否存在
    if not os.path.exists(excel_file_path):
        print(f"错误: Excel 文件 '{excel_file_path}' 不存在")
        print("请先运行天气数据收集脚本生成 Excel 文件")
        return

    # 执行转换
    excel_to_mysql_sql(excel_file_path, sql_file_path, table_name)


if __name__ == "__main__":
    main()