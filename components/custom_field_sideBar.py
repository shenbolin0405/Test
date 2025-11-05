"""
    侧边栏自定义字段渲染组件
"""
import pandas as pd
import streamlit as st

from appUtils.field import get_all_tables, get_table_fields_with_comments, insert_field_records, get_distinct_values, \
    query_records, get_all_records, delete_records, update_record


def render_add_function():
    st.header("新增自定义字段")
    st.write("请选择数据库中的表和字段")

    # 获取所有表
    tables_with_comments, err = get_all_tables()
    if err:
        st.error(err)
        return

    if not tables_with_comments:
        st.warning("未在project数据库中找到任何表")
        return

    def format_table_option(table_dict):
        # table_dict 的格式是 {'table_name': 't_users', 'table_comment': '用户表'}
        return f"{table_dict['table_comment']} ({table_dict['table_name']})"

    selected_table_dict = st.selectbox(
        "从数据库选择表:",
        options=tables_with_comments,  # 选项是完整的字典列表
        format_func=format_table_option,  # 使用我们的格式化函数来显示
        index=None,
        placeholder="请选择一张表"
    )

    if not selected_table_dict:
        return

    table_option = selected_table_dict['table_name']


    # 获取字段及注释
    fields_with_comments, err = get_table_fields_with_comments(table_option)
    if err:
        st.error(err)
        return

    if not fields_with_comments:
        st.warning("未找到该表的字段信息")
        return

    # 选择字段
    st.subheader("2. 选择字段（显示中文注释）")
    st.write("请勾选需要记录的字段：")
    selected_fields = []
    cols = st.columns(5)
    for i, (field_name, comment) in enumerate(fields_with_comments):
        with cols[i % 5]:
            if st.checkbox(f"{comment}", key=field_name):
                selected_fields.append(field_name)

    # 显示选中字段
    if selected_fields:
        field_comment_map = {f: c for f, c in fields_with_comments}
        selected_comments = [field_comment_map[f] for f in selected_fields]
        st.info(f"已选择 {len(selected_fields)} 个字段: {', '.join(selected_comments)}")

    # 输入信息并保存
    st.subheader("3. 输入信息")
    username = st.session_state.username
    custom_category = st.text_input("请输入自定义类别:", placeholder="例如: 设备基本信息")

    if st.button("保存记录"):
        if username and selected_fields and custom_category:
            success, msg = insert_field_records(
                username, table_option, selected_fields, custom_category
            )
            if success:
                st.success(msg)
            else:
                st.error(msg)
        else:
            st.warning("请完善用户名、字段选择和自定义类别")


# ------------------------------
# 2. 查询功能模块
# ------------------------------
def render_query_function():
    st.header("查询自定义字段记录")

    # 获取筛选条件候选值
    users, _ = get_distinct_values("users")
    tables, _ = get_distinct_values("table_name")
    categories, _ = get_distinct_values("custom_category")

    # 筛选条件输入
    st.subheader("查询条件")
    col1, col2 = st.columns(2)
    with col1:
        id_filter = st.text_input("按ID查询", placeholder="输入记录ID")
        user_filter = st.selectbox(
            "按用户名筛选", [""] + users,
            format_func=lambda x: "全部用户" if x == "" else x
        )
    with col2:
        table_filter = st.selectbox(
            "按表名筛选", [""] + tables,
            format_func=lambda x: "全部表名" if x == "" else x
        )
        category_filter = st.selectbox(
            "按自定义类别筛选", [""] + categories,
            format_func=lambda x: "全部类别" if x == "" else x
        )

    field_filter = st.text_input("按字段名筛选（模糊匹配）", placeholder="输入字段名关键词")

    # 构建查询条件
    query_conditions = {
        "id": id_filter,
        "users": user_filter,
        "table_name": table_filter,
        "field_name": field_filter,
        "custom_category": category_filter
    }

    # 处理ID条件（确保数字）
    if id_filter:
        try:
            query_conditions["id"] = int(id_filter)
        except ValueError:
            st.error("ID必须是数字")
            query_conditions["id"] = ""

    # 执行查询
    st.subheader("查询结果")
    if st.button("执行查询"):
        results, err = query_records(query_conditions)
        if err:
            st.error(err)
        else:
            if results:
                df = pd.DataFrame(results)[["id", "users", "table_name", "field_name", "custom_category"]]
                st.dataframe(df, use_container_width=True)
                st.success(f"共查询到 {len(results)} 条记录")
            else:
                st.info("没有符合条件的记录")

    # 查看全部
    if st.button("查看所有记录", type="secondary"):
        results, err = query_records({})
        if err:
            st.error(err)
        else:
            if results:
                df = pd.DataFrame(results)[["id", "users", "table_name", "field_name", "custom_category"]]
                st.dataframe(df, use_container_width=True)
                st.success(f"共 {len(results)} 条记录")
            else:
                st.info("表中没有记录")


# ------------------------------
# 3. 修改/删除功能模块（保持不变）
# ------------------------------
def render_edit_delete_function():
    # 初始化会话状态
    import pandas as pd
    if 'df' not in st.session_state:
        st.session_state.df = pd.DataFrame()
    if 'edited_rows' not in st.session_state:
        st.session_state.edited_rows = {}
    if 'deleted_ids' not in st.session_state:
        st.session_state.deleted_ids = set()
    if 'editing_id' not in st.session_state:
        st.session_state.editing_id = None

    # 加载数据
    def load_data():
        records, _, _ = get_all_records(page=1, page_size=1000)
        return pd.DataFrame(records) if records else pd.DataFrame(columns=[
            "id", "users", "table_name", "field_name", "custom_category"
        ])

    # 首次加载
    if st.session_state.df.empty:
        with st.spinner("加载数据中..."):
            st.session_state.df = load_data()

    st.header("记录管理")

    # 过滤已删除记录
    display_df = st.session_state.df[~st.session_state.df["id"].isin(st.session_state.deleted_ids)].copy()

    # 处理ID为空(NaN)的情况，替换为唯一临时ID
    import pandas as pd
    if 'id' in display_df.columns:
        # 为NaN的id生成唯一临时值
        mask = display_df['id'].isna()
        if mask.any():
            # 使用索引生成临时ID，确保唯一
            display_df.loc[mask, 'id'] = [f"temp_{i}" for i in display_df[mask].index]

    # 列宽配置
    column_widths = {
        "id": 2, "users": 3, "table_name": 3,
        "field_name": 3, "custom_category": 3, "actions": 3
    }

    if not display_df.empty:
        # 表头
        header_cols = st.columns([column_widths[col] for col in column_widths.keys()])
        header_cols[0].markdown("<span class='header-text'>**ID**</span>", unsafe_allow_html=True)
        header_cols[1].markdown("<span class='header-text'>**用户名**</span>", unsafe_allow_html=True)
        header_cols[2].markdown("<span class='header-text'>**表名**</span>", unsafe_allow_html=True)
        header_cols[3].markdown("<span class='header-text'>**字段名**</span>", unsafe_allow_html=True)
        header_cols[4].markdown("<span class='header-text'>**自定义类别**</span>", unsafe_allow_html=True)
        header_cols[5].markdown("<span class='header-text'>**操作**</span>", unsafe_allow_html=True)

        # 逐行显示
        for idx, row in display_df.iterrows():
            row_id = row["id"]
            is_editing = (st.session_state.editing_id == row_id)

            # 初始化编辑数据
            if is_editing and row_id not in st.session_state.edited_rows:
                st.session_state.edited_rows[row_id] = {
                    "users": row["users"],
                    "table_name": row["table_name"],
                    "field_name": row["field_name"],
                    "custom_category": row["custom_category"]
                }

            # 行容器
            cols = st.columns([column_widths[col] for col in column_widths.keys()])

            # 显示ID（不可编辑）
            cols[0].markdown(f"<span class='data-cell'>{row_id}</span>", unsafe_allow_html=True)

            # 用户名（可编辑）
            if is_editing:
                new_val = cols[1].text_input(
                    "", value=st.session_state.edited_rows[row_id]["users"],
                    key=f"users_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                    label_visibility="collapsed"
                )
                st.session_state.edited_rows[row_id]["users"] = new_val
            else:
                cols[1].markdown(f"<span class='data-cell'>{row['users']}</span>", unsafe_allow_html=True)

            # 表名（可编辑）
            if is_editing:
                new_val = cols[2].text_input(
                    "", value=st.session_state.edited_rows[row_id]["table_name"],
                    key=f"table_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                    label_visibility="collapsed"
                )
                st.session_state.edited_rows[row_id]["table_name"] = new_val
            else:
                cols[2].markdown(f"<span class='data-cell'>{row['table_name']}</span>", unsafe_allow_html=True)

            # 字段名（可编辑）
            if is_editing:
                new_val = cols[3].text_input(
                    "", value=st.session_state.edited_rows[row_id]["field_name"],
                    key=f"field_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                    label_visibility="collapsed"
                )
                st.session_state.edited_rows[row_id]["field_name"] = new_val
            else:
                cols[3].markdown(f"<span class='data-cell'>{row['field_name']}</span>", unsafe_allow_html=True)

            # 自定义类别（可编辑）
            if is_editing:
                new_val = cols[4].text_input(
                    "", value=st.session_state.edited_rows[row_id]["custom_category"],
                    key=f"cat_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                    label_visibility="collapsed"
                )
                st.session_state.edited_rows[row_id]["custom_category"] = new_val
            else:
                cols[4].markdown(f"<span class='data-cell'>{row['custom_category']}</span>", unsafe_allow_html=True)

            # 操作按钮
            btn_cols = cols[5].columns(2)
            with btn_cols[0]:
                if is_editing:
                    if st.button("取消", key=f"cancel_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                                use_container_width=True):
                        st.session_state.editing_id = None
                        st.session_state.edited_rows.pop(row_id, None)
                        st.rerun()
                else:
                    if st.button("修改", key=f"edit_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                                use_container_width=True):
                        st.session_state.editing_id = row_id
                        st.rerun()
            with btn_cols[1]:
                if st.button("删除", key=f"delete_{row_id}_{idx}",  # ########## 修改：添加idx确保唯一 ##########
                            use_container_width=True):
                    st.session_state.deleted_ids.add(row_id)
                    if row_id == st.session_state.editing_id:
                        st.session_state.editing_id = None
                        st.session_state.edited_rows.pop(row_id, None)
                    st.rerun()
    else:
        st.info("暂无记录")

    # 保存按钮
    col_left, col_mid, col_right = st.columns([1, 1, 1])
    with col_mid:
        if st.button("保存所有更改", use_container_width=False):
            if not st.session_state.edited_rows and not st.session_state.deleted_ids:
                st.warning("没有需要保存的更改")
                return

            with st.spinner("正在保存..."):
                success_count = 0
                errors = []

                # 处理删除
                if st.session_state.deleted_ids:
                    del_success, del_msg = delete_records(list(st.session_state.deleted_ids))
                    if del_success:
                        success_count += len(st.session_state.deleted_ids)
                    else:
                        errors.append(f"删除失败: {del_msg}")

                # 处理修改
                for row_id, updated_data in st.session_state.edited_rows.items():
                    upd_success, upd_msg = update_record(
                        row_id,
                        updated_data["users"],
                        updated_data["custom_category"]
                    )
                    if upd_success:
                        success_count += 1
                    else:
                        errors.append(f"更新ID {row_id} 失败: {upd_msg}")

                # 显示结果
                if success_count > 0:
                    st.success(f"成功处理 {success_count} 条记录")
                if errors:
                    st.error("以下操作失败:")
                    for err in errors:
                        st.error(err)

                # 重置状态
                st.session_state.edited_rows = {}
                st.session_state.deleted_ids = set()
                st.session_state.editing_id = None
                st.session_state.df = load_data()
                st.rerun()

