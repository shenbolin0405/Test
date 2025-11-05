# utils/excel_util.py
import io
from io import BytesIO
import pandas as pd

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side


def to_excel_bytes(df: pd.DataFrame):
    """将 DataFrame 转换为可供下载的 Excel 二进制数据"""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='EnrichedData')
    return output.getvalue()

def generate_excel_file(df: pd.DataFrame) -> BytesIO:
    """
    生成高度格式化的Excel文件，并智能地将ID列设置为文本格式。
    """
    wb = Workbook()
    ws = wb.active

    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # 添加列名
    column_names = df.columns.tolist()
    ws.append(column_names)

    # 格式化表头
    for col_idx, col_name in enumerate(column_names, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal='center')
        cell.fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        cell.border = thin_border

    # 1. 找出哪些列是ID列
    id_column_indices = []
    for idx, col_name in enumerate(column_names, start=1):
        if 'id' in str(col_name).lower() or '号' in str(col_name):
            id_column_indices.append(idx)

    # 2. 添加数据行，并对ID列进行特殊格式化
    for row_idx, (_, row_data) in enumerate(df.iterrows(), start=2):
        # ws.append(row_data.tolist()) # 我们将逐个单元格添加，以便设置格式

        for col_idx, cell_value in enumerate(row_data, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=cell_value)

            # 检查当前列是否是ID列
            if col_idx in id_column_indices:
                # '@' 是Excel中代表“文本”格式的代码
                cell.number_format = '@'


            # 应用通用样式
            cell.alignment = Alignment(horizontal='left', vertical='center')
            cell.border = thin_border

    ws.freeze_panes = "A2"

    # 调整列宽
    for col_idx in range(1, ws.max_column + 1):
        max_length = 0
        col_letter = get_column_letter(col_idx)
        for row_idx in range(1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if cell.value:
                cell_length = len(str(cell.value))
                if cell_length > max_length:
                    max_length = cell_length
        # 增加一点padding，并设置一个最大宽度
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[col_letter].width = adjusted_width

    excel_buffer = BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)
    return excel_buffer