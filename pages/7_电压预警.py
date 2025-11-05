import streamlit as st
import pandas as pd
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

authenticator.page_guard()

# 隐藏右上角streamlit标识
hide()

# 页面配置
# --- 页面基础配置 ---
st.set_page_config(
    layout="wide",
    page_title="电压超标网元查询",
    initial_sidebar_state="expanded"
)

# 数据库初始化
db_manager = DatabaseManager()
st.session_state.db_manager = db_manager


def get_voltage_exceed_ne(start_date, end_date, threshold, min_count):
    """
    查询指定时间段内电压超过阈值的网元
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')

    # 注意：电压单位是100微伏，所以阈值需要乘以10000
    sql = f"""
    SELECT 
        net_name,
        COUNT(*) as exceed_count,
        MAX(voltage) as max_voltage,
        MIN(query_time) as first_exceed_time,
        MAX(query_time) as last_exceed_time
    FROM ai_optical_module_dynamic_info 
    WHERE voltage > {threshold * 10000}
        AND query_time >= '{start_date_str}'
        AND query_time <= '{end_date_str}'
    GROUP BY net_name
    HAVING COUNT(*) >= {min_count}
    ORDER BY exceed_count DESC
    """
    result, _ = execute_query(sql)
    if isinstance(result, list):
        return pd.DataFrame(result) if result else pd.DataFrame()
    return result if isinstance(result, pd.DataFrame) else pd.DataFrame()


def get_ne_exceed_details(net_name, start_date, end_date, threshold):
    """
    获取指定网元的详细电压超标记录
    """
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')
    end_date_str = end_date.strftime('%Y-%m-%d 23:59:59')

    sql = f"""
    SELECT 
        query_time as record_time,
        voltage,
        temperature,
        transmission_mode,
        wavelength_nm
    FROM ai_optical_module_dynamic_info 
    WHERE net_name = '{net_name}'
        AND voltage > {threshold * 10000}
        AND query_time >= '{start_date_str}'
        AND query_time <= '{end_date_str}'
    ORDER BY query_time DESC
    """
    result, _ = execute_query(sql)
    if isinstance(result, list):
        return pd.DataFrame(result) if result else pd.DataFrame()
    return result if isinstance(result, pd.DataFrame) else pd.DataFrame()


def main():
    """主界面"""
    render_page_header("电压超标网元查询")

    # 初始化session状态
    if 'volt_query_submitted' not in st.session_state:
        st.session_state.volt_query_submitted = False
    if 'volt_selected_ne' not in st.session_state:
        st.session_state.volt_selected_ne = None
    if 'volt_ne_details' not in st.session_state:
        st.session_state.volt_ne_details = None
    if 'volt_ne_df' not in st.session_state:
        st.session_state.volt_ne_df = pd.DataFrame()

    # 查询条件容器
    with st.container(border=True):

        cols = st.columns(4)
        default_end = datetime.now()
        default_start = datetime(2025, 6, 1)

        start_date = cols[0].date_input("开始日期", value=default_start, max_value=datetime.now())
        end_date = cols[1].date_input("结束日期", value=default_end, max_value=datetime.now())
        threshold = cols[2].number_input("电压阈值(V)", min_value=0.0, value=3.3, step=0.1,
                                         help="数据库中电压单位是100微伏")
        min_count = cols[3].number_input("最少超标次数", min_value=1, value=28)

        if start_date > end_date:
            st.error("开始日期不能晚于结束日期")
            st.stop()

        if st.button("查询"):
            with st.spinner("正在查询数据..."):
                start_dt = datetime.combine(start_date, datetime.min.time())
                end_dt = datetime.combine(end_date, datetime.max.time())

                ne_df = get_voltage_exceed_ne(start_dt, end_dt, threshold, min_count)

                st.session_state.volt_query_submitted = True
                st.session_state.volt_ne_df = ne_df
                st.session_state.volt_start_date = start_dt
                st.session_state.volt_end_date = end_dt
                st.session_state.volt_threshold = threshold
                st.session_state.volt_min_count = min_count
                st.session_state.volt_selected_ne = None
                st.session_state.volt_ne_details = None

                st.toast(
                    f"查询完成! 找到 {len(ne_df)} 个符合条件的网元" if not ne_df.empty else "查询完成，未找到符合条件的网元")
                st.rerun()

    # 显示查询结果
    if st.session_state.volt_query_submitted and not st.session_state.volt_ne_df.empty:
        ne_df = st.session_state.volt_ne_df
        st.divider()
        st.subheader("超标网元列表")

        if 'first_exceed_time' in ne_df.columns:
            ne_df['first_exceed_time'] = pd.to_datetime(ne_df['first_exceed_time']).dt.strftime('%Y-%m-%d %H:%M')
        if 'last_exceed_time' in ne_df.columns:
            ne_df['last_exceed_time'] = pd.to_datetime(ne_df['last_exceed_time']).dt.strftime('%Y-%m-%d %H:%M')

        # 表格标题
        cols_h = st.columns([2.5, 1.5, 1.5, 2, 1.5])
        cols_h[0].markdown("**网元名称**")
        cols_h[1].markdown("**超标次数**")
        cols_h[2].markdown("**最高电压**")
        cols_h[3].markdown("**首次超标时间**")
        cols_h[4].markdown("**操作**")

        # 表格数据
        for idx, row in ne_df.iterrows():
            cols_d = st.columns([2.5, 1.5, 1.5, 2, 1.5])
            cols_d[0].write(row['net_name'])
            cols_d[1].write(f"{row['exceed_count']}次")
            max_voltage_v = row['max_voltage'] / 10000 if 'max_voltage' in row else 0
            cols_d[2].write(f"{max_voltage_v:.2f}V")
            cols_d[3].write(row.get('first_exceed_time', '-'))
            if cols_d[4].button("查看详情", key=f"volt_detail_{row['net_name']}_{idx}"):
                st.session_state.volt_selected_ne = row['net_name']
                st.session_state.volt_ne_details = None
                st.rerun()

    # 显示选中的网元详情
    if st.session_state.volt_selected_ne:
        st.divider()
        st.subheader(f"网元 {st.session_state.volt_selected_ne} 的详细电压超标记录")

        if st.session_state.volt_ne_details is None:
            with st.spinner("加载详细记录..."):
                details_df = get_ne_exceed_details(
                    st.session_state.volt_selected_ne,
                    st.session_state.volt_start_date,
                    st.session_state.volt_end_date,
                    st.session_state.volt_threshold
                )
                st.session_state.volt_ne_details = details_df

        details_df = st.session_state.volt_ne_details

        if details_df.empty:
            st.warning("未找到该网元的详细电压记录")
        else:
            if 'record_time' in details_df.columns:
                details_df['record_time'] = pd.to_datetime(details_df['record_time']).dt.strftime('%Y-%m-%d %H:%M')
            if 'voltage' in details_df.columns:
                details_df['voltage_v'] = details_df['voltage'] / 10000

            st.dataframe(details_df, column_config={
                "record_time": "时间",
                "voltage_v": st.column_config.NumberColumn("电压(V)", format="%.2f V"),
                "temperature": st.column_config.NumberColumn("温度(℃)", format="%.1f ℃"),
                "transmission_mode": "传输模式",
                "wavelength_nm": "波长(nm)"
            }, use_container_width=True)

            csv = details_df.to_csv(index=False).encode('utf-8-sig')
            st.download_button(label="下载详细数据", data=csv,
                               file_name=f"ne_{st.session_state.volt_selected_ne}_voltage_details.csv", mime="text/csv")

        if st.button("返回列表"):
            st.session_state.volt_selected_ne = None
            st.session_state.volt_ne_details = None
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