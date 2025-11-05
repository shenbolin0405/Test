import re


def clean_generated_sql(sql_text):
    """
    清洗生成的SQL，去除 '''sql {SQL}''' 格式的包裹标记

    Args:
        sql_text (str): 可能包含标记的SQL文本

    Returns:
        str: 清洗后的纯SQL语句
    """
    print("清洗中")

    if not sql_text:
        return ""

    # 模式1：匹配 '''sql {SQL}''' 格式
    pattern1 = r"'''(?:sql)?\s*(.*?)\s*'''"

    # 模式2：匹配 ```sql {SQL} ``` 格式（有些模型用这个）
    pattern2 = r"```(?:sql)?\s*(.*?)\s*```"

    # 先尝试匹配第一种模式
    match1 = re.search(pattern1, sql_text, re.DOTALL)
    if match1:
        return match1.group(1).strip()

    # 再尝试匹配第二种模式
    match2 = re.search(pattern2, sql_text, re.DOTALL)
    if match2:
        return match2.group(1).strip()

    # 如果没有匹配到标记格式，直接返回原文本（去除首尾空白）
    return sql_text.strip()