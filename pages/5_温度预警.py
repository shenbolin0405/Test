import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import sys
import os

from appUtils.database_manager import DatabaseManager
from components.page_head import render_page_header
from css import hide
from userLogin import authenticator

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

authenticator.page_guard()

# 页面配置
# --- 页面基础配置 ---
st.set_page_config(
    layout="wide",
    page_title="温度超标预警分析",
    initial_sidebar_state="expanded"
)

# 数据库初始化
db_manager = DatabaseManager()
st.session_state.db_manager = db_manager


# 设置中文字体支持
def set_chinese_font():
    """设置matplotlib中文字体支持"""
    try:
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False
    except:
        try:
            plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'DejaVu Sans']
            plt.rcParams['axes.unicode_minus'] = False
        except:
            st.warning("无法设置中文字体，图表中的中文可能无法正确显示")


def get_temperature_exceed_ne(start_date, end_date, board_temp_threshold, min_count):
    """
    查询指定时间段内单板温度超过阈值的网元
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')

    temp_condition = f"board_temp > {board_temp_threshold}"
    max_temp_field = "MAX(board_temp) as max_temperature"

    sql = f"""
    SELECT 
        net_name,
        COUNT(*) as exceed_count,
        {max_temp_field},
        MIN(query_time) as first_exceed_time,
        MAX(query_time) as last_exceed_time
    FROM ai_temperature_data 
    WHERE {temp_condition}
        AND query_time >= '{start_date_str}'
        AND query_time <= '{end_date_str}'
    GROUP BY net_name
    HAVING COUNT(*) >= {min_count}
    ORDER BY exceed_count DESC
    """
    result, _ = execute_query(sql)
    if isinstance(result, list):
        return pd.DataFrame(result) if result else pd.DataFrame()
    elif isinstance(result, pd.DataFrame):
        return result
    return pd.DataFrame()


def get_ne_exceed_details(net_name, start_date, end_date, board_temp_threshold):
    """
    获取指定网元的详细单板温度超标记录
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')
    temp_condition = f"board_temp > {board_temp_threshold}"

    sql = f"""
    SELECT 
        t.query_time as record_time,
        t.net_name,
        COALESCE(s.site_name, '未知站名') as site_name,
        t.cabinet_no,
        t.frame_no,
        t.slot_no,
        t.board_temp,
        t.amplifier_temp
    FROM ai_temperature_data t
    LEFT JOIN ai_ne_site_mapping s ON t.net_name COLLATE utf8mb4_unicode_ci = s.net_name COLLATE utf8mb4_unicode_ci
    WHERE t.net_name = '{net_name}'
        AND {temp_condition}
        AND t.query_time >= '{start_date_str}'
        AND t.query_time <= '{end_date_str}'
    ORDER BY t.query_time DESC
    """
    result, _ = execute_query(sql)
    if isinstance(result, list):
        return pd.DataFrame(result) if result else pd.DataFrame()
    elif isinstance(result, pd.DataFrame):
        return result
    return pd.DataFrame()


def create_temperature_trend_chart(details_df, threshold):
    """
    创建单板温度趋势折线图
    """
    if details_df.empty:
        return None

    set_chinese_font()
    details_df['record_time'] = pd.to_datetime(details_df['record_time'])

    fig, ax = plt.subplots(figsize=(12, 6))

    ax.plot(details_df['record_time'], details_df['board_temp'], marker='o', linewidth=2, label='单板温度')
    ax.axhline(y=threshold, color='red', linestyle='--', alpha=0.7, label=f'阈值 ({threshold}℃)')

    ax.set_xlabel('时间', fontsize=12)
    ax.set_ylabel('温度 (℃)', fontsize=12)
    ax.set_title('单板温度变化趋势', fontsize=14, fontweight='bold')
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.xticks(rotation=45, ha='right')
    if len(details_df) > 10:
        fig.set_figwidth(14)
        plt.xticks(rotation=60, ha='right')
    plt.tight_layout()
    return fig


def main():
    """主界面"""
    render_page_header("温度超标网元查询")

    # 初始化 session_state
    if 'query_submitted' not in st.session_state:
        st.session_state.query_submitted = False
    if 'selected_ne' not in st.session_state:
        st.session_state.selected_ne = None
    if 'ne_details' not in st.session_state:
        st.session_state.ne_details = None
    if 'ne_df' not in st.session_state:
        st.session_state.ne_df = pd.DataFrame()

    # 查询条件容器
    with st.container(border=True):

        cols = st.columns(4)
        default_end = datetime.now()
        default_start = datetime(2025, 6, 1)

        start_date = cols[0].date_input("开始日期", value=default_start, max_value=datetime.now())
        end_date = cols[1].date_input("结束日期", value=default_end, max_value=datetime.now())
        board_temp_threshold = cols[2].number_input("单板温度阈值(℃)", min_value=0, value=85, step=1)
        min_count = cols[3].number_input("最少超标次数", min_value=1, value=15)

        if start_date > end_date:
            st.error("开始日期不能晚于结束日期")
            st.stop()

        # 查询按钮
        if st.button("查询",width=100,):
            st.session_state.selected_ne = st.session_state.ne_details
            with st.spinner("正在查询数据..."):
                start_dt = datetime.combine(start_date, datetime.min.time())
                end_dt = datetime.combine(end_date, datetime.max.time())

                ne_df = get_temperature_exceed_ne(start_dt, end_dt, board_temp_threshold, min_count)

                st.session_state.query_submitted = True
                st.session_state.ne_df = ne_df
                st.session_state.start_date = start_dt
                st.session_state.end_date = end_dt
                st.session_state.board_temp_threshold = board_temp_threshold
                st.session_state.min_count = min_count
                st.session_state.selected_ne = None
                st.session_state.ne_details = None

                if ne_df.empty:
                    st.toast("未找到符合条件的网元")
                else:
                    st.toast(f"找到 {len(ne_df)} 个符合条件的网元")
                st.rerun()

    # 查询结果显示区域
    if st.session_state.query_submitted and not st.session_state.ne_df.empty:
        st.divider()
        st.subheader("超标网元列表")

        ne_df = st.session_state.ne_df

        if 'first_exceed_time' in ne_df.columns:
            ne_df['first_exceed_time'] = pd.to_datetime(ne_df['first_exceed_time']).dt.strftime('%Y-%m-%d %H:%M')
        if 'last_exceed_time' in ne_df.columns:
            ne_df['last_exceed_time'] = pd.to_datetime(ne_df['last_exceed_time']).dt.strftime('%Y-%m-%d %H:%M')

        # 表格标题
        cols_h = st.columns([2.5, 1.5, 1.5, 2, 1.5])
        cols_h[0].markdown("**网元名称**")
        cols_h[1].markdown("**超标次数**")
        cols_h[2].markdown("**最高温度**")
        cols_h[3].markdown("**首次超标时间**")
        cols_h[4].markdown("**操作**")

        # 表格数据
        for idx, row in ne_df.iterrows():
            cols_d = st.columns([2.5, 1.5, 1.5, 2, 1.5])
            cols_d[0].write(row['net_name'])
            cols_d[1].write(f"{row['exceed_count']}次")
            cols_d[2].write(f"{row.get('max_temperature', 0)}℃")
            cols_d[3].write(row.get('first_exceed_time', '-'))
            if cols_d[4].button("查看详情", key=f"detail_{row['net_name']}_{idx}"):
                st.session_state.selected_ne = row['net_name']
                st.session_state.ne_details = None
                st.rerun()

    # 详情显示区域
    if st.session_state.selected_ne:
        st.divider()
        st.subheader(f"网元 {st.session_state.selected_ne} 的详细温度超标记录")

        if st.session_state.ne_details is None:
            with st.spinner("加载详细记录..."):
                details_df = get_ne_exceed_details(
                    st.session_state.selected_ne, st.session_state.start_date, st.session_state.end_date,
                    st.session_state.board_temp_threshold
                )
                st.session_state.ne_details = details_df

        details_df = st.session_state.ne_details

        if details_df.empty:
            st.warning("未找到该网元的详细温度记录")
        else:
            if isinstance(details_df, list):
                details_df = pd.DataFrame(details_df)

            st.subheader("温度趋势图")
            fig = create_temperature_trend_chart(details_df, st.session_state.board_temp_threshold)
            if fig:
                st.pyplot(fig)
            else:
                st.warning("无法生成温度趋势图")

            st.subheader("详细数据")
            st.dataframe(details_df, column_config={
                "record_time": "时间", "net_name": "网元名称", "site_name": "站名",
                "cabinet_no": "柜号", "frame_no": "框号", "slot_no": "槽号",
                "board_temp": st.column_config.NumberColumn("单板温度(℃)", format="%d ℃"),
                "amplifier_temp": st.column_config.NumberColumn("功放温度(℃)", format="%d ℃")
            }, use_container_width=True)

            csv = details_df.to_csv(index=False).encode('utf-8-sig')
            st.download_button(label="下载详细数据", data=csv,
                               file_name=f"ne_{st.session_state.selected_ne}_details.csv", mime="text/csv")

        if st.button("返回列表"):
            st.session_state.selected_ne = None
            st.session_state.ne_details = None
            st.rerun()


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