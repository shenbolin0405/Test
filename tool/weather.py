import requests
import pandas as pd
from datetime import datetime, timedelta
import time


def get_weather_description(weather_code):
    """将天气代码转换为描述性文本"""
    weather_codes = {
        0: "晴天", 1: "主要晴天", 2: "局部多云", 3: "多云",
        45: "雾", 48: "冻雾", 51: "轻度毛毛雨", 53: "中度毛毛雨",
        55: "密集毛毛雨", 56: "轻度冻毛毛雨", 57: "密集冻毛毛雨",
        61: "轻度雨", 63: "中度雨", 65: "大雨", 66: "轻度冻雨",
        67: "重度冻雨", 71: "轻度雪", 73: "中度雪", 75: "大雪",
        77: "雪粒", 80: "轻度雨阵雨", 81: "中度雨阵雨", 82: "大雨阵雨",
        85: "轻度雪阵雨", 86: "大雪阵雨", 95: "雷暴", 96: "轻度冰雹雷暴",
        99: "重度冰雹雷暴"
    }
    return weather_codes.get(weather_code, "未知天气")


def get_wind_direction(degrees):
    """将风向度数转换为方向描述"""
    if degrees is None:
        return "未知"

    directions = ["北", "东北", "东", "东南", "南", "西南", "西", "西北"]
    index = round(degrees / 45) % 8
    return directions[index]


def safe_average(values):
    """安全计算平均值，处理None值"""
    if not values:
        return None

    # 过滤掉None值
    valid_values = [v for v in values if v is not None]

    if not valid_values:
        return None

    return sum(valid_values) / len(valid_values)


def get_historical_weather_openmeteo(latitude, longitude, date):
    """使用Open-Meteo API获取历史天气数据"""
    # 将日期转换为所需的格式
    start_date = end_date = datetime.strptime(date, "%Y%m%d").strftime("%Y-%m-%d")

    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode,windspeed_10m_max,winddirection_10m_dominant",
        "hourly": "relativehumidity_2m",
        "timezone": "auto"
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        # 检查API是否返回错误
        if "error" in data:
            print(f"Open-Meteo API错误: {data['error']}")
            return None

        if "daily" in data and data["daily"]["time"]:
            # 安全地获取小时数据中的平均值
            humidity_values = data["hourly"].get("relativehumidity_2m", [])
            humidity_avg = safe_average(humidity_values)

            return {
                "date": data["daily"]["time"][0],
                "tempMax": data["daily"]["temperature_2m_max"][0],
                "tempMin": data["daily"]["temperature_2m_min"][0],
                "precip": data["daily"]["precipitation_sum"][0],
                "weathercode": data["daily"]["weathercode"][0],
                "windSpeed": data["daily"]["windspeed_10m_max"][0],
                "windDirection": data["daily"]["winddirection_10m_dominant"][0],
                "humidity": round(humidity_avg) if humidity_avg is not None else None,
                "weatherDesc": get_weather_description(data["daily"]["weathercode"][0])
            }
        else:
            print(f"日期 {date} 没有可用数据")
            return None

    except requests.exceptions.Timeout:
        print(f"日期 {date} 请求超时")
        return None
    except requests.exceptions.RequestException as e:
        print(f"日期 {date} 网络请求错误: {e}")
        return None
    except (KeyError, IndexError, ValueError) as e:
        print(f"日期 {date} 数据解析错误: {e}")
        return None


def get_weather_data_for_range(latitude, longitude, start_date, end_date):
    """获取指定日期范围内的天气数据"""
    # 将日期字符串转换为datetime对象
    start = datetime.strptime(start_date, "%Y%m%d")
    end = datetime.strptime(end_date, "%Y%m%d")

    # 计算日期范围
    date_range = []
    current_date = start
    while current_date <= end:
        date_range.append(current_date.strftime("%Y%m%d"))
        current_date += timedelta(days=1)

    weather_data_list = []

    # 获取每个日期的天气数据
    for i, date in enumerate(date_range):
        print(f"正在获取 {date} 的数据 ({i + 1}/{len(date_range)})...")

        # 添加延迟以避免请求过于频繁
        if i > 0 and i % 10 == 0:
            time.sleep(1)

        weather_data = get_historical_weather_openmeteo(latitude, longitude, date)

        if weather_data:
            weather_data_list.append(weather_data)
        else:
            # 即使获取失败也添加一个空记录
            weather_data_list.append({
                "date": datetime.strptime(date, "%Y%m%d").strftime("%Y-%m-%d"),
                "tempMax": None,
                "tempMin": None,
                "precip": None,
                "weathercode": None,
                "windSpeed": None,
                "windDirection": None,
                "humidity": None,
                "weatherDesc": "无数据"
            })

    return weather_data_list


def save_to_excel(weather_data_list, filename):
    """将天气数据保存到Excel文件"""
    # 创建DataFrame
    df = pd.DataFrame(weather_data_list)

    # 重命名列以使其更易读
    df.rename(columns={
        "date": "日期",
        "weatherDesc": "天气状况",
        "tempMax": "最高温度(°C)",
        "tempMin": "最低温度(°C)",
        "humidity": "湿度(%)",
        "windSpeed": "风速(km/h)",
        "windDirection": "风向(度)",
        "precip": "降水量(mm)",
        "weathercode": "天气代码"
    }, inplace=True)

    # 添加风向描述列
    df["风向"] = df["风向(度)"].apply(get_wind_direction)

    # 重新排列列的顺序
    df = df[["日期", "天气状况", "最高温度(°C)", "最低温度(°C)", "湿度(%)",
             "风速(km/h)", "风向(度)", "风向", "降水量(mm)", "天气代码"]]

    # 保存到Excel文件
    df.to_excel(filename, index=False)
    print(f"数据已保存到 {filename}")


def main():
    # 郑州的经纬度
    zhengzhou_lat = 34.7578
    zhengzhou_lon = 113.6496

    # 设置日期范围：2025年1月1日到2025年9月13日
    start_date = "20250801"
    end_date = "20250913"

    print(f"正在获取郑州 {start_date} 到 {end_date} 的天气数据...")

    # 获取天气数据
    weather_data_list = get_weather_data_for_range(zhengzhou_lat, zhengzhou_lon, start_date, end_date)

    if weather_data_list:
        # 保存到Excel文件
        filename = f"郑州天气数据_{start_date}_{end_date}.xlsx"
        save_to_excel(weather_data_list, filename)

        # 打印一些统计信息
        valid_records = sum(1 for data in weather_data_list if data["tempMax"] is not None)
        print(f"\n数据获取完成！共获取 {len(weather_data_list)} 天数据，其中 {valid_records} 天有有效数据")
    else:
        print("无法获取任何天气数据")


if __name__ == "__main__":
    main()