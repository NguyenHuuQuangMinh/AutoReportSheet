from flask import Flask, render_template, jsonify, request
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime, timezone, timedelta
import logging
import atexit
import os
from threading import Lock
from dotenv import load_dotenv
from report_sync import sync_report, set_config, get_config

# Bangkok timezone (UTC+7)
BANGKOK_TZ = timezone(timedelta(hours=7))

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY',
                           'default-secret-key-change-in-production')

sync_history = []
MAX_HISTORY = 50
current_status = {
    'is_running': False,
    'last_run': None,
    'next_run': None,
    'total_runs': 0,
    'successful_runs': 0,
    'failed_runs': 0
}
sync_lock = Lock()


def scheduled_sync():
    global current_status

    if not sync_lock.acquire(blocking=False):
        logger.warning("Sync job đã đang chạy, bỏ qua lần này")
        return

    try:
        logger.info("=" * 60)
        logger.info("BẮT ĐẦU ĐỒNG BỘ TẠI: %s",
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        logger.info("=" * 60)

        current_status['is_running'] = True
        current_status['total_runs'] += 1

        result = sync_report()

        current_status['last_run'] = result['timestamp']

        if result['success']:
            current_status['successful_runs'] += 1
        else:
            current_status['failed_runs'] += 1

        sync_history.insert(0, result)
        if len(sync_history) > MAX_HISTORY:
            sync_history.pop()

        logger.info("=" * 60)
        logger.info("KẾT THÚC ĐỒNG BỘ - %s",
                    "THÀNH CÔNG ✓" if result['success'] else "THẤT BẠI ✗")
        logger.info("=" * 60)
    finally:
        current_status['is_running'] = False
        sync_lock.release()


scheduler = BackgroundScheduler()
scheduler.add_job(func=scheduled_sync,
                  trigger=IntervalTrigger(minutes=5),
                  id='sync_job',
                  name='Đồng bộ báo cáo mỗi 5 phút',
                  replace_existing=True)
scheduler.start()

logger.info("✓ Scheduler đã khởi động - Sẽ chạy mỗi 5 phút")
logger.info("✓ Lần chạy đầu tiên sẽ bắt đầu sau 5 phút")

atexit.register(lambda: scheduler.shutdown())


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/status')
def get_status():
    jobs = scheduler.get_jobs()
    next_run_time = None
    if jobs:
        next_run_time = jobs[0].next_run_time.isoformat(
        ) if jobs[0].next_run_time else None

    return jsonify({
        'current_status': current_status,
        'next_run': next_run_time,
        'scheduler_running': scheduler.running
    })


@app.route('/api/history')
def get_history():
    return jsonify({'history': sync_history[:20]})


@app.route('/api/trigger', methods=['POST'])
def manual_trigger():
    global current_status

    if not sync_lock.acquire(blocking=False):
        return jsonify({
            'success': False,
            'message': 'Sync job đã đang chạy, vui lòng đợi'
        }), 409

    try:
        logger.info("MANUAL TRIGGER - Chạy đồng bộ ngay lập tức")
        current_status['is_running'] = True
        current_status['total_runs'] += 1

        result = sync_report()

        current_status['last_run'] = result['timestamp']

        if result['success']:
            current_status['successful_runs'] += 1
        else:
            current_status['failed_runs'] += 1

        sync_history.insert(0, result)
        if len(sync_history) > MAX_HISTORY:
            sync_history.pop()

        return jsonify(result)
    except Exception as e:
        logger.exception("Lỗi khi chạy manual trigger:")
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        current_status['is_running'] = False
        sync_lock.release()


@app.route('/api/config', methods=['GET'])
def get_current_config():
    """Get current REPORT_URL and GOOGLE_SHEET_ID"""
    try:
        config = get_config()
        return jsonify({
            'success': True,
            'report_url': config['report_url'],
            'google_sheet_id': config['google_sheet_id']
        })
    except Exception as e:
        logger.exception("Lỗi khi lấy cấu hình:")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500


@app.route('/api/config', methods=['POST'])
def update_config():
    """Update REPORT_URL and GOOGLE_SHEET_ID and restart scheduler"""
    try:
        data = request.json
        report_url = data.get('report_url')
        google_sheet_id = data.get('google_sheet_id')
        
        if not report_url or not google_sheet_id:
            return jsonify({
                'success': False,
                'message': 'Cần cung cấp report_url và google_sheet_id'
            }), 400
        
        # Stop scheduler
        if scheduler.running:
            logger.info("Đang dừng scheduler để cập nhật cấu hình...")
            scheduler.remove_job('sync_job')
        
        # Update config
        set_config(report_url=report_url, google_sheet_id=google_sheet_id)
        logger.info(f"Cập nhật REPORT_URL: {report_url[:50]}...")
        logger.info(f"Cập nhật GOOGLE_SHEET_ID: {google_sheet_id[:20]}...")
        
        # Restart scheduler
        scheduler.add_job(
            func=scheduled_sync,
            trigger=IntervalTrigger(minutes=5),
            id='sync_job',
            name='Đồng bộ báo cáo mỗi 5 phút',
            replace_existing=True
        )
        
        # Reset sync history and status
        global sync_history, current_status
        sync_history = []
        current_status = {
            'is_running': False,
            'last_run': None,
            'next_run': None,
            'total_runs': 0,
            'successful_runs': 0,
            'failed_runs': 0
        }
        
        return jsonify({
            'success': True,
            'message': 'Cấu hình đã được cập nhật và scheduler đã khởi động lại'
        })
    except Exception as e:
        logger.exception("Lỗi khi cập nhật cấu hình:")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500


@app.route('/health')
def health():
    return jsonify({
        'status': 'healthy',
        'scheduler_running': scheduler.running,
        'timestamp': datetime.now().isoformat()
    })


if __name__ == '__main__':
    logger.info("=" * 60)
    logger.info("KHỞI ĐỘNG ỨNG DỤNG ĐỒNG BỘ BÁO CÁO 24/7")
    logger.info("Scheduler: Mỗi 5 phút")
    logger.info("Dashboard: http://0.0.0.0:5000")
    logger.info("=" * 60)
    app.run(host='0.0.0.0', port=5000, debug=False)
