import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import sys
import os

from appUtils.database_manager import DatabaseManager
from components.page_head import render_page_header
from css import hide
from userLogin import authenticator

authenticator.page_guard()

# 添加项目根目录到Python路径
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    from appUtils.session_manager import get_session_value
    from appUtils.db_utils import execute_query
except ImportError as e:
    st.error(f"导入错误: {e}")
    st.error("请确保在项目根目录下运行此脚本")
    st.stop()

# 隐藏右上角streamlit标识
hide()

# 页面配置
# --- 页面基础配置 ---
st.set_page_config(
    layout="wide",
    page_title="温度差异分析",
    initial_sidebar_state="expanded"
)

# 数据库初始化
db_manager = DatabaseManager()
st.session_state.db_manager = db_manager


def get_fan_board_temperature(start_date, end_date):
    """
    获取风扇板单板温度数据
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')

    sql = f"""
    SELECT 
        net_name,
        query_time,
        cabinet_num,
        frame_num,
        slot_num,
        board_temp
    FROM ai_temperature_data 
    WHERE query_time >= '{start_date_str}'
        AND query_time <= '{end_date_str}'
        AND board_temp IS NOT NULL
    ORDER BY net_name, query_time
    """
    result, _ = execute_query(sql)
    if isinstance(result, list):
        return pd.DataFrame(result) if result else pd.DataFrame()
    return result if isinstance(result, pd.DataFrame) else pd.DataFrame()


def get_ai_optical_module_dynamic_info(start_date, end_date):
    """
    获取光模块温度数据
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')

    sql = f"""
    SELECT 
        net_name,
        query_time,
        temperature as optical_temp
    FROM ai_optical_module_dynamic_info 
    WHERE query_time >= '{start_date_str}'
        AND query_time <= '{end_date_str}'
        AND temperature IS NOT NULL
    ORDER BY net_name, query_time
    """
    result, _ = execute_query(sql)
    if isinstance(result, list):
        return pd.DataFrame(result) if result else pd.DataFrame()
    return result if isinstance(result, pd.DataFrame) else pd.DataFrame()


def calculate_temperature_difference(fan_df, optical_df, threshold=300):
    """
    计算温度差异并识别异常数据
    """
    if fan_df.empty or optical_df.empty:
        return pd.DataFrame()

    fan_avg = fan_df.groupby('net_name')['board_temp'].mean().reset_index()
    fan_avg.columns = ['net_name', 'avg_fan_temp']
    optical_avg = optical_df.groupby('net_name')['optical_temp'].mean().reset_index()
    optical_avg.columns = ['net_name', 'avg_optical_temp']

    merged_df = pd.merge(fan_avg, optical_avg, on='net_name', how='inner')
    merged_df['temp_difference'] = merged_df['avg_fan_temp'] - merged_df['avg_optical_temp']
    merged_df['abs_difference'] = abs(merged_df['temp_difference'])
    merged_df['status'] = merged_df['abs_difference'].apply(lambda x: '异常' if x > threshold else '正常')

    try:
        site_mapping_sql = "SELECT net_name, site_name, area FROM ai_ne_site_mapping WHERE net_name IS NOT NULL"
        site_mapping, _ = execute_query(site_mapping_sql)
        if isinstance(site_mapping, list) and len(site_mapping) > 0:
            site_df = pd.DataFrame(site_mapping)
            merged_df = pd.merge(merged_df, site_df, on='net_name', how='left')
        else:
            merged_df['site_name'] = '未知站名'
            merged_df['area'] = '未知区域'
    except Exception:
        merged_df['site_name'] = '未知站名'
        merged_df['area'] = '未知区域'

    abnormal_df = merged_df[merged_df['status'] == '异常'].sort_values('abs_difference', ascending=False)
    return abnormal_df


def get_detailed_comparison(net_name, start_date, end_date):
    """
    获取指定网元的详细温度对比数据
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')

    fan_sql = f"""
    SELECT query_time, cabinet_num, frame_num, slot_num, board_temp
    FROM ai_temperature_data 
    WHERE net_name = '{net_name}' AND query_time >= '{start_date_str}' AND query_time <= '{end_date_str}' AND board_temp IS NOT NULL
    ORDER BY query_time
    """
    fan_details, _ = execute_query(fan_sql)

    optical_sql = f"""
    SELECT query_time, temperature as optical_temp
    FROM ai_optical_module_dynamic_info 
    WHERE net_name = '{net_name}' AND query_time >= '{start_date_str}' AND query_time <= '{end_date_str}' AND temperature IS NOT NULL
    ORDER BY query_time
    """
    optical_details, _ = execute_query(optical_sql)

    fan_df = pd.DataFrame(fan_details) if isinstance(fan_details, list) and fan_details else pd.DataFrame()
    optical_df = pd.DataFrame(optical_details) if isinstance(optical_details,
                                                             list) and optical_details else pd.DataFrame()
    return fan_df, optical_df


def main():
    """主界面"""

    render_page_header("风扇板与光模块温度差异分析")

    # 初始化session状态
    if 'temp_diff_submitted' not in st.session_state:
        st.session_state.temp_diff_submitted = False
    if 'temp_diff_results' not in st.session_state:
        st.session_state.temp_diff_results = pd.DataFrame()
    if 'selected_comparison_ne' not in st.session_state:
        st.session_state.selected_comparison_ne = None

    # 创建查询条件的容器
    with st.container(border=True):
        # 将四个输入项放在一行
        cols = st.columns(4)
        default_end = datetime.now()
        default_start = datetime(2025, 6, 1)

        start_date = cols[0].date_input("开始日期", value=default_start, max_value=datetime.now())
        end_date = cols[1].date_input("结束日期", value=default_end, max_value=datetime.now())
        threshold = cols[2].number_input("异常阈值(℃)", min_value=0, value=300, step=10,
                                         help="风扇板温度与光模块温度差异的绝对值超过此阈值将被标记为异常")
        min_records = cols[3].number_input("最少数据记录数", min_value=1, value=35,
                                           help="每个网元至少需要的数据记录数，用于计算平均温度")

        if start_date > end_date:
            st.error("开始日期不能晚于结束日期")
            st.stop()

        # "开始分析" 按钮
        if st.button("开始分析"):
            with st.spinner("正在分析温度数据..."):
                start_dt = datetime.combine(start_date, datetime.min.time())
                end_dt = datetime.combine(end_date, datetime.max.time())

                fan_data = get_fan_board_temperature(start_dt, end_dt)
                optical_data = get_ai_optical_module_dynamic_info(start_dt, end_dt)

                if fan_data.empty or optical_data.empty:
                    st.toast("指定时间范围内缺少风扇板或光模块数据。")
                    st.stop()

                results_df = calculate_temperature_difference(fan_data, optical_data, threshold)

                fan_count = fan_data.groupby('net_name').size()
                optical_count = optical_data.groupby('net_name').size()

                valid_nes = [
                    net_name for net_name in results_df['net_name']
                    if fan_count.get(net_name, 0) >= min_records and optical_count.get(net_name, 0) >= min_records
                ]
                results_df = results_df[results_df['net_name'].isin(valid_nes)]

                st.session_state.temp_diff_submitted = True
                st.session_state.temp_diff_results = results_df
                st.session_state.start_date = start_dt
                st.session_state.end_date = end_dt
                st.session_state.threshold = threshold
                st.session_state.selected_comparison_ne = None

                st.toast(
                    f"分析完成! 发现 {len(results_df)} 个异常网元" if not results_df.empty else "分析完成，未找到符合条件的异常网元")
                st.rerun()

    # 显示分析结果
    if st.session_state.temp_diff_submitted and not st.session_state.temp_diff_results.empty:
        results_df = st.session_state.temp_diff_results

        st.divider()
        st.subheader("分析结果概览")
        col1, col2, col3 = st.columns(3)
        col1.metric("异常网元数", len(results_df))
        col2.metric("最大温差", f"{results_df['abs_difference'].max():.1f}℃")
        col3.metric("平均温差", f"{results_df['abs_difference'].mean():.1f}℃")

        st.subheader("异常网元列表")
        display_df = results_df[['net_name', 'site_name', 'area', 'avg_fan_temp', 'avg_optical_temp', 'temp_difference',
                                 'abs_difference']].copy()
        display_df.columns = ['网元名称', '站名', '区域', '风扇板均温(℃)', '光模块均温(℃)', '温度差异(℃)',
                              '绝对差值(℃)']
        for col in ['风扇板均温(℃)', '光模块均温(℃)', '温度差异(℃)', '绝对差值(℃)']:
            display_df[col] = display_df[col].round(1)

        st.dataframe(display_df, use_container_width=True, height=400)

        csv = results_df.to_csv(index=False, encoding='utf-8-sig')
        st.download_button(label="下载异常数据", data=csv,
                           file_name=f"temp_anomaly_{datetime.now().strftime('%Y%m%d')}.csv", mime="text/csv")

        st.divider()
        st.subheader("详细对比")
        selected_ne = st.selectbox("选择网元查看详细对比", options=results_df['net_name'].tolist(), key="ne_selector")

        if selected_ne:
            with st.spinner("加载详细数据..."):
                fan_details, optical_details = get_detailed_comparison(selected_ne, st.session_state.start_date,
                                                                       st.session_state.end_date)
                if not fan_details.empty and not optical_details.empty:
                    st.write("**风扇板温度数据**")
                    st.dataframe(fan_details,
                                 column_config={"query_time": "时间", "cabinet_no": "机柜号", "frame_no": "机框号",
                                                "slot_no": "槽位号",
                                                "board_temp": st.column_config.NumberColumn("温度(℃)", format="%d ℃")},
                                 use_container_width=True, height=200)

                    st.write("**光模块温度数据**")
                    st.dataframe(optical_details, column_config={"query_time": "时间",
                                                                 "optical_temp": st.column_config.NumberColumn(
                                                                     "温度(℃)", format="%d ℃")},
                                 use_container_width=True, height=200)

                    c1, c2 = st.columns(2)
                    c1.metric("风扇板平均温度", f"{fan_details['board_temp'].mean():.1f}℃",
                              delta=f"范围: {fan_details['board_temp'].min():.1f}~{fan_details['board_temp'].max():.1f}℃")
                    c2.metric("光模块平均温度", f"{optical_details['optical_temp'].mean():.1f}℃",
                              delta=f"范围: {optical_details['optical_temp'].min():.1f}~{optical_details['optical_temp'].max():.1f}℃")
                else:
                    st.warning("未找到该网元的详细温度数据")


if __name__ == "__main__":
    main()



# 自定义蓝色按钮的CSS
    st.markdown("""
         <style>
             div.stButton > button:first-child {
                background-color: #ECF5FF; /* 非常淡的蓝色背景 */
                color: #409EFF;/* 主蓝色文字 */
                border: none; /* 无边框，更简洁 */
                border-radius: 0.5rem;
             }
             div.stButton > button:first-child:hover {
                 background-color: #66b1ff; /* 鼠标悬停时稍亮 */
                 color: white;
                 border: none;
             }
         </style>""", unsafe_allow_html=True)