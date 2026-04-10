from flask import Flask, render_template, request
import pandas as pd
import sqlite3
import os

app = Flask(__name__)
DB_FILE = 'data.db'
REQUIRED_COLUMNS = [
    'ID', '필수여부', '프로젝트', '공정', '설비', '라인', '유닛', '메이커',
    '수량', '단가', '금액', 'PO년도'
] + [f'사양{i}' for i in range(1, 11)]


def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def load_data_from_db():
    if not os.path.exists(DB_FILE):
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    conn = get_db_connection()
    try:
        df = pd.read_sql_query('SELECT * FROM data', conn)
    except Exception:
        df = pd.DataFrame(columns=REQUIRED_COLUMNS)
    finally:
        conn.close()
    return df


def save_data_from_excel(file_stream):
    df = pd.read_excel(file_stream, engine='openpyxl')
    for column in REQUIRED_COLUMNS:
        if column not in df.columns:
            df[column] = ''
    df = df[REQUIRED_COLUMNS]

    df['수량'] = pd.to_numeric(df['수량'], errors='coerce').fillna(0)
    df['단가'] = pd.to_numeric(df['단가'], errors='coerce').fillna(0)
    df['금액'] = pd.to_numeric(df['금액'], errors='coerce')
    df['금액'] = df['금액'].fillna(df['수량'] * df['단가'])

    conn = get_db_connection()
    df.to_sql('data', conn, if_exists='replace', index=False)
    conn.close()


@app.route('/', methods=['GET', 'POST'])
def index():
    upload_message = ''
    query_message = ''
    show_data = False
    filters = {}
    df = load_data_from_db()

    if request.method == 'POST':
        excel_file = request.files.get('excel_file')
        if excel_file and excel_file.filename:
            try:
                save_data_from_excel(excel_file)
                df = load_data_from_db()
                upload_message = '엑셀 업로드가 완료되었습니다. 조회 조건을 선택해 주세요.'
            except Exception as e:
                upload_message = f'엑셀 업로드 실패: {e}'
        else:
            filters['프로젝트'] = request.form.get('project')
            filters['공정'] = request.form.get('process')
            filters['설비'] = request.form.get('equipment')
            filters['라인'] = request.form.get('line')
            filters['메이커'] = request.form.get('maker')

            if df.empty:
                query_message = '데이터가 없습니다. 먼저 엑셀 파일을 업로드하세요.'
            else:
                for col, val in filters.items():
                    if val:
                        df = df[df[col] == val]
                show_data = True
                if df.empty:
                    query_message = '조회 조건에 해당하는 데이터가 없습니다.'

    filter_options = {
        'projects': sorted(df['프로젝트'].dropna().unique().tolist()),
        'processes': sorted(df['공정'].dropna().unique().tolist()),
        'equipments': sorted(df['설비'].dropna().unique().tolist()),
        'lines': sorted(df['라인'].dropna().unique().tolist()),
        'makers': sorted(df['메이커'].dropna().unique().tolist()),
        'units': sorted(df['유닛'].dropna().unique().tolist()),
        'units_by_equipment': {}
    }

    unit_required = {'Unit A': True, 'Unit B': False, 'Unit C': True, 'Unit D': False, 'Unit E': True}
    if not df.empty:
        for (eq, unit), group in df.dropna(subset=['설비', '유닛']).groupby(['설비', '유닛']):
            specs = {}
            for i in range(1, 11):
                column_name = f'사양{i}'
                values = group[column_name].dropna().astype(str).unique().tolist()
                specs[column_name] = ', '.join(values) if values else ''
            entry = {
                'name': unit,
                'required': unit_required.get(unit, False),
                'specs': specs
            }
            filter_options['units_by_equipment'].setdefault(eq, []).append(entry)

    table_html = ''
    raw_data = []
    if show_data and not df.empty:
        # 그룹화하여 요약
        grouped = df.groupby(['프로젝트', '공정', '설비', '라인', '메이커'], dropna=False)
        summary_data = []
        for name, group in grouped:
            row = {
                '프로젝트': name[0],
                '공정': name[1],
                '설비': name[2],
                '라인': name[3],
                '메이커': name[4],
                '금액': int(group['금액'].sum())
            }
            for i in range(1, 11):
                col = f'사양{i}'
                values = group[col].dropna().astype(str).unique().tolist()
                row[col] = ', '.join(values) if values else ''
            summary_data.append(row)
        summary_df = pd.DataFrame(summary_data)
        table_html = summary_df.to_html(index=False, classes='table table-striped table-hover')
        raw_data = summary_df.to_dict(orient='records')

    return render_template(
        'index.html',
        table=table_html,
        raw_data=raw_data,
        filter_options=filter_options,
        selected_filters=filters,
        show_data=show_data,
        upload_message=upload_message,
        query_message=query_message
    )


if __name__ == '__main__':
    app.run(debug=True)