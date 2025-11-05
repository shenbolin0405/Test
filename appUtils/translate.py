import pandas as pd
import sqlparse
import streamlit as st
from collections import Counter
from sqlparse.sql import Identifier


def translate_dataframe_columns(sql: str, df: pd.DataFrame, column_map: dict) -> pd.DataFrame:
    """
    动态地、基于SQL上下文来翻译DataFrame的列名，并处理潜在的重复中文名。

    Args:
        sql (str): 用于生成DataFrame的SQL查询语句。
        df (pd.DataFrame): 从数据库返回的原始DataFrame。
        column_map (dict): 形如 {'table_name.column_name': '中文注释'} 的全局映射字典。

    Returns:
        pd.DataFrame: 一个新的、列名被翻译过的DataFrame。
    """
    # 如果输入不合法，直接返回原始DataFrame，避免错误
    if df is None or df.empty or not column_map:
        return df

    # 创建一个副本进行操作，不修改原始传入的df
    df_display = df.copy()

    try:
        # --- 步骤 1: 解析SQL，获取查询涉及的表名 ---
        parsed = sqlparse.parse(sql)[0]

        tables_and_aliases = {}
        tokens = list(parsed.flatten())

        for i, token in enumerate(tokens):
            if token.ttype is sqlparse.tokens.Keyword and token.normalized in ('FROM', 'JOIN'):
                next_token_idx = i + 1
                # 跳过空格
                while next_token_idx < len(tokens) and tokens[next_token_idx].is_whitespace:
                    next_token_idx += 1

                if next_token_idx < len(tokens):
                    identifier = tokens[next_token_idx]
                    if isinstance(identifier, Identifier):
                        real_name = identifier.get_real_name()
                        alias = identifier.get_alias()
                        tables_and_aliases[alias if alias else real_name] = real_name

        # --- 步骤 2: 生成初步的翻译字典 ---
        # 这个字典可能会产生重复的中文名
        initial_rename_map = {}
        for original_col in df_display.columns:
            # 默认情况下，翻译后的名字就是它自己
            translated_name = original_col

            matching_keys = [key for key in column_map if key.endswith(f".{original_col}")]

            if matching_keys:
                # 即使有多个匹配（比如跨表同名），我们优先使用第一个找到的注释
                translated_name = column_map[matching_keys[0]]

            initial_rename_map[original_col] = translated_name

        # --- 步骤 3: 检查并解决中文名冲突 ---

        # 预演一下重命名后的结果
        potential_new_columns = [initial_rename_map.get(col, col) for col in df_display.columns]

        # 计算每个名字的出现次数
        name_counts = Counter(potential_new_columns)

        # 找出所有出现超过一次的名字
        duplicates = {name for name, count in name_counts.items() if count > 1}

        final_rename_map = {}

        if not duplicates:
            # 如果没有冲突，直接使用初始的map
            final_rename_map = initial_rename_map
        else:
            print(f"检测到重复的中文列名: {duplicates}")
            # 如果有冲突，则启动去重逻辑
            seen_counts = Counter()

            # 遍历原始列名，重新构建一个无冲突的 rename_map
            for old_name in df_display.columns:
                new_name = initial_rename_map.get(old_name, old_name)

                if new_name in duplicates:
                    # 如果当前名字是重复的
                    seen_counts[new_name] += 1
                    # 如果不是第一次见到这个名字，就给它加上后缀
                    if seen_counts[new_name] > 1:
                        final_rename_map[old_name] = f"{new_name} ({seen_counts[new_name]})"
                    else:
                        # 第一次见到，保持原样
                        final_rename_map[old_name] = new_name
                else:
                    # 如果不是重复的名字，直接采纳
                    final_rename_map[old_name] = new_name

        # --- 步骤 4: 应用最终的、无冲突的翻译字典 ---
        df_display.rename(columns=final_rename_map, inplace=True)

    except Exception as e:
        # 如果在任何步骤发生错误，向用户显示警告，并返回原始DataFrame
        st.warning(f"列名智能翻译失败，将显示原始字段名。错误详情: {e}")
        return df  # 返回原始的、未被修改的副本

    return df_display