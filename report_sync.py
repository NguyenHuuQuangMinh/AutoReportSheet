import requests
import pandas as pd
import gspread
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from requests_ntlm import HttpNtlmAuth
from io import BytesIO
import xlrd
import os
import logging
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

# Bangkok timezone (UTC+7)
BANGKOK_TZ = timezone(timedelta(hours=7))

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global config that can be updated at runtime
REPORT_URL = os.getenv('REPORT_URL')
USERNAME = os.getenv('NTLM_USERNAME')
PASSWORD = os.getenv('NTLM_PASSWORD')
GOOGLE_SHEET_ID = os.getenv('GOOGLE_SHEET_ID')

def set_config(report_url=None, google_sheet_id=None):
    """Update configuration at runtime"""
    global REPORT_URL, GOOGLE_SHEET_ID
    if report_url:
        REPORT_URL = report_url
    if google_sheet_id:
        GOOGLE_SHEET_ID = google_sheet_id

def get_config():
    """Get current configuration"""
    return {
        'report_url': REPORT_URL,
        'google_sheet_id': GOOGLE_SHEET_ID
    }
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

if not all([REPORT_URL, USERNAME, PASSWORD, GOOGLE_SHEET_ID]):
    raise ValueError(
        "Missing required environment variables. Please check .env file.")


class ReportSyncError(Exception):
    pass


def download_excel_report():
    try:
        logger.info("Bắt đầu tải xuống báo cáo Excel...")
        response = requests.get(REPORT_URL,
                                auth=HttpNtlmAuth(USERNAME, PASSWORD),
                                timeout=60)

        if response.status_code != 200:
            raise ReportSyncError(
                f"Không tải được report. Status code: {response.status_code}")

        logger.info("Tải xuống báo cáo thành công!")
        return BytesIO(response.content)
    except requests.exceptions.Timeout:
        raise ReportSyncError("Timeout khi tải xuống báo cáo")
    except requests.exceptions.RequestException as e:
        raise ReportSyncError(f"Lỗi khi tải xuống báo cáo: {str(e)}")


def parse_excel_to_dataframes(excel_bytes):
    dfs = {}
    try:
        xls = pd.ExcelFile(excel_bytes, engine='openpyxl')
        sheet_names = xls.sheet_names
        read_engine = 'openpyxl'
        logger.info(f"Đọc file Excel (XLSX) với {len(sheet_names)} sheets")
    except Exception as e:
        logger.info(f"Không thể đọc bằng openpyxl, thử xlrd... ({str(e)})")
        excel_bytes.seek(0)
        try:
            wb = xlrd.open_workbook(file_contents=excel_bytes.read())
            sheet_names = wb.sheet_names()
            read_engine = 'xlrd'
            logger.info(f"Đọc file Excel (XLS) với {len(sheet_names)} sheets")
        except Exception as e2:
            raise ReportSyncError(f"Không thể đọc file Excel: {str(e2)}")

    for sheet_name in sheet_names:
        try:
            if read_engine == 'openpyxl':
                df = pd.read_excel(xls,
                                   sheet_name=sheet_name,
                                   engine='openpyxl')
            else:
                sheet = wb.sheet_by_name(sheet_name)
                data = [sheet.row_values(r) for r in range(sheet.nrows)]
                max_len = max(len(r) for r in data) if data else 0
                normalized = [r + [""] * (max_len - len(r)) for r in data]
                df = pd.DataFrame(normalized)
                if len(df) > 0:
                    df.columns = df.iloc[0]
                    df = df[1:].reset_index(drop=True)

            df = df.fillna("")
            dfs[sheet_name] = df
            logger.info(
                f"Sheet '{sheet_name}': {df.shape[0]} rows, {df.shape[1]} columns"
            )
        except Exception as e:
            logger.warning(f"Không thể đọc sheet '{sheet_name}': {str(e)}")
            continue

    if not dfs:
        raise ReportSyncError("Không có sheet nào được đọc thành công")

    return dfs


def get_google_credentials():
    creds = None
    if os.path.isfile("token.json"):
        try:
            creds = Credentials.from_authorized_user_file("token.json", SCOPES)
        except Exception as e:
            logger.warning(f"Không thể đọc token.json: {str(e)}")

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                logger.info("Làm mới Google token...")
                creds.refresh(Request())
                with open("token.json", "w") as token:
                    token.write(creds.to_json())
            except Exception as e:
                raise ReportSyncError(f"Không thể refresh token: {str(e)}")
        else:
            raise ReportSyncError(
                "Token không hợp lệ và không thể refresh. Cần authenticate lại."
            )

    return creds


def upload_to_google_sheets(dfs):
    try:
        logger.info("Bắt đầu upload lên Google Sheets...")
        creds = get_google_credentials()
        client = gspread.authorize(creds)
        spreadsheet = client.open_by_key(GOOGLE_SHEET_ID)

        while len(spreadsheet.worksheets()) > 1:
            try:
                spreadsheet.del_worksheet(spreadsheet.worksheets()[-1])
            except Exception as e:
                logger.warning(f"Không thể xóa worksheet: {str(e)}")
                break

        first = True
        for sheet_name, df in dfs.items():
            try:
                if first:
                    ws = spreadsheet.sheet1
                    ws.update_title(sheet_name[:100])
                    ws.clear()
                    first = False
                else:
                    ws = spreadsheet.add_worksheet(title=sheet_name[:100],
                                                   rows=df.shape[0] + 10,
                                                   cols=df.shape[1] + 5)

                ws.update([df.columns.tolist()] + df.values.tolist())
                logger.info(f"Upload sheet '{sheet_name}' thành công!")
            except Exception as e:
                logger.error(f"Lỗi khi upload sheet '{sheet_name}': {str(e)}")
                raise

        logger.info("Upload tất cả sheet lên Google Sheets thành công!")
        return True
    except Exception as e:
        raise ReportSyncError(f"Lỗi khi upload lên Google Sheets: {str(e)}")


def sync_report():
    start_time = datetime.now(BANGKOK_TZ)
    result = {
        'success': False,
        'message': '',
        'timestamp': start_time.isoformat(),
        'duration': 0
    }

    try:
        excel_bytes = download_excel_report()
        dfs = parse_excel_to_dataframes(excel_bytes)
        upload_to_google_sheets(dfs)

        end_time = datetime.now(BANGKOK_TZ)
        duration = (end_time - start_time).total_seconds()

        result['success'] = True
        result['message'] = f"Đồng bộ thành công {len(dfs)} sheets"
        result['duration'] = duration
        logger.info(f"✓ Hoàn thành trong {duration:.2f}s")

    except ReportSyncError as e:
        end_time = datetime.now(BANGKOK_TZ)
        duration = (end_time - start_time).total_seconds()
        result['message'] = str(e)
        result['duration'] = duration
        logger.error(f"✗ Lỗi: {str(e)}")
    except Exception as e:
        end_time = datetime.now(BANGKOK_TZ)
        duration = (end_time - start_time).total_seconds()
        result['message'] = f"Lỗi không xác định: {str(e)}"
        result['duration'] = duration
        logger.exception("Lỗi không xác định:")

    return result
