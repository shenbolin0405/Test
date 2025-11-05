# 将此文件保存为: pages/3_⚡_电压查询.py

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import sys
import os

# 添加项目根目录到Python路径
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    from common.session_manager import get_session_value
    from utils.db_utils import execute_query
except ImportError as e:
    st.error(f"导入错误: {e}")
    st.error("请确保在项目根目录下运行此脚本")
    st.stop()

# 页面配置
st.set_page_config(
    page_title="电压超标网元查询",
    layout="wide",
    page_icon="⚡"
)


def get_voltage_exceed_ne(days, threshold, min_count):
    """
    查询指定天数内电压超过阈值的网元
    """
    # 计算起始时间
    start_date = datetime.now() - timedelta(days=days)
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')

    # 构建SQL查询 - 根据实际表结构调整
    sql = f"""
    SELECT 
        ne_name,
        COUNT(*) as exceed_count,
        MAX(voltage) as max_voltage,
        MIN(query_time) as first_exceed_time,
        MAX(query_time) as last_exceed_time
    FROM optical_module_dynamic_info 
    WHERE voltage > {threshold * 10000}  -- 注意：电压单位是100微伏，需要转换
        AND query_time >= '{start_date_str}'
    GROUP BY ne_name
    HAVING COUNT(*) >= {min_count}
    ORDER BY exceed_count DESC
    """

    # 执行查询
    result, _ = execute_query(sql)

    # 处理可能的列表返回值
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            # 如果是字典列表，转换为DataFrame
            return pd.DataFrame(result)
        else:
            # 如果是空列表或其他类型的列表，返回空DataFrame
            return pd.DataFrame()
    elif isinstance(result, pd.DataFrame):
        return result
    else:
        return pd.DataFrame()


def get_ne_exceed_details(ne_name, days, threshold):
    """
    获取指定网元的详细电压超标记录
    """
    # 计算起始时间
    start_date = datetime.now() - timedelta(days=days)
    start_date_str = start_date.strftime('%Y-%m-%d %H:%M:%S')

    # 构建SQL查询 - 根据实际表结构调整
    sql = f"""
    SELECT 
        query_time as record_time,
        voltage,
        temperature,
        transmission_mode,
        wavelength_nm
    FROM optical_module_dynamic_info 
    WHERE ne_name = '{ne_name}'
        AND voltage > {threshold * 10000}  -- 注意：电压单位是100微伏，需要转换
        AND query_time >= '{start_date_str}'
    ORDER BY query_time DESC
    """

    # 执行查询
    result, _ = execute_query(sql)

    # 处理可能的列表返回值
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            # 如果是字典列表，转换为DataFrame
            return pd.DataFrame(result)
        else:
            # 如果是空列表或其他类型的列表，返回空DataFrame
            return pd.DataFrame()
    elif isinstance(result, pd.DataFrame):
        return result
    else:
        return pd.DataFrame()


def main():
    """主界面"""
    st.header('⚡ 电压超标网元查询')

    # 初始化session状态
    if 'query_submitted' not in st.session_state:
        st.session_state.query_submitted = False
    if 'selected_ne' not in st.session_state:
        st.session_state.selected_ne = None
    if 'ne_details' not in st.session_state:
        st.session_state.ne_details = None
    if 'ne_df' not in st.session_state:
        st.session_state.ne_df = pd.DataFrame()

    # 检查登录状态和数据库连接
    if not get_session_value('logged_in') or not get_session_value('db_connected'):
        st.warning("请先登录并连接数据库")
        return

    # 创建查询表单
    with st.form("voltage_query_form"):
        col1, col2, col3 = st.columns(3)

        with col1:
            days = st.number_input("查询天数", min_value=1, max_value=365, value=7)

        with col2:
            threshold = st.number_input("电压阈值(V)", min_value=0.0, value=3.3, step=0.1)
            st.caption("注意：数据库中的电压单位是100微伏")

        with col3:
            min_count = st.number_input("最少超标次数", min_value=1, value=3)

        submitted = st.form_submit_button("查询", type="primary")

    # 处理查询
    if submitted:
        with st.spinner("正在查询数据..."):
            ne_df = get_voltage_exceed_ne(days, threshold, min_count)

            # 保存查询结果到session状态
            st.session_state.query_submitted = True
            st.session_state.ne_df = ne_df
            st.session_state.days = days
            st.session_state.threshold = threshold
            st.session_state.min_count = min_count
            st.session_state.selected_ne = None
            st.session_state.ne_details = None

            # 检查查询结果是否为空
            if ne_df is None or (hasattr(ne_df, 'empty') and ne_df.empty) or (
                    isinstance(ne_df, list) and len(ne_df) == 0):
                st.info("未找到符合条件的网元")
                return

            # 显示查询结果
            st.success(f"找到 {len(ne_df)} 个符合条件的网元")

    # 如果有查询结果，显示结果
    if st.session_state.query_submitted and not st.session_state.ne_df.empty:
        ne_df = st.session_state.ne_df

        # 确保ne_df是DataFrame
        if isinstance(ne_df, list):
            ne_df = pd.DataFrame(ne_df)

        # 格式化时间列
        if 'first_exceed_time' in ne_df.columns:
            ne_df['first_exceed_time'] = pd.to_datetime(ne_df['first_exceed_time']).dt.strftime('%Y-%m-%d %H:%M')
        if 'last_exceed_time' in ne_df.columns:
            ne_df['last_exceed_time'] = pd.to_datetime(ne_df['last_exceed_time']).dt.strftime('%Y-%m-%d %H:%M')

        # 显示表格
        for idx, row in ne_df.iterrows():
            col1, col2, col3, col4, col5 = st.columns([2, 1, 1, 2, 2])

            with col1:
                st.write(row['ne_name'])

            with col2:
                st.write(f"{row['exceed_count']}次")

            with col3:
                # 将电压从100微伏单位转换为伏特
                max_voltage_v = row['max_voltage'] / 10000 if 'max_voltage' in row else 0
                st.write(f"{max_voltage_v:.2f}V")

            with col4:
                st.write(row.get('first_exceed_time', '-'))

            with col5:
                if st.button("查看详情", key=f"detail_{row['ne_name']}_{idx}"):
                    st.session_state.selected_ne = row['ne_name']
                    st.session_state.ne_details = None  # 重置详情
                    # 使用st.rerun()来立即刷新页面
                    st.rerun()

        # 显示选中的网元详情
        if st.session_state.selected_ne:
            st.divider()
            st.subheader(f"网元 {st.session_state.selected_ne} 的详细电压超标记录")

            # 只有在点击了查看详情按钮后才加载详情
            if st.session_state.ne_details is None:
                with st.spinner("加载详细记录..."):
                    details_df = get_ne_exceed_details(
                        st.session_state.selected_ne,
                        st.session_state.days,
                        st.session_state.threshold
                    )
                    st.session_state.ne_details = details_df

            details_df = st.session_state.ne_details

            # 检查详情查询结果是否为空
            if details_df is None or (hasattr(details_df, 'empty') and details_df.empty) or (
                    isinstance(details_df, list) and len(details_df) == 0):
                st.warning("未找到该网元的详细电压记录")
                return

            # 确保details_df是DataFrame
            if isinstance(details_df, list):
                details_df = pd.DataFrame(details_df)

            # 格式化时间列
            if 'record_time' in details_df.columns:
                details_df['record_time'] = pd.to_datetime(details_df['record_time']).dt.strftime('%Y-%m-%d %H:%M')

            # 转换电压单位为伏特
            if 'voltage' in details_df.columns:
                details_df['voltage_v'] = details_df['voltage'] / 10000

            # 显示详细记录
            st.dataframe(
                details_df,
                column_config={
                    "record_time": "时间",
                    "voltage_v": st.column_config.NumberColumn("电压(V)", format="%.2f V"),
                    "temperature": st.column_config.NumberColumn("温度(℃)", format="%.1f ℃"),
                    "transmission_mode": "传输模式",
                    "wavelength_nm": "波长(nm)"
                },
                use_container_width=True
            )

            # 提供下载按钮
            csv = details_df.to_csv(index=False)
            st.download_button(
                label="下载详细数据",
                data=csv,
                file_name=f"ne_{st.session_state.selected_ne}_voltage_details.csv",
                mime="text/csv"
            )

            # 添加返回按钮
            if st.button("返回列表"):
                st.session_state.selected_ne = None
                st.session_state.ne_details = None
                st.rerun()


if __name__ == "__main__":
    main()