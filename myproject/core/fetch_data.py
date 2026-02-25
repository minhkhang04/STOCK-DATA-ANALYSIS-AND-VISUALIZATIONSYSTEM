import yfinance as yf
from datetime import datetime, timezone
from datetime import datetime, timezone, timedelta
from influxdb_client import Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS
from .influxdb_client import InfluxDBConnection
import pandas as pd

# 1. Nâng cấp danh sách lên 20 cổ phiếu
SYMBOLS = [
    "AAPL", "GOOG", "AMZN", "MSFT", "META", "TSLA", "NFLX", "NVDA", "INTC", "AMD",
    "JPM", "V", "JNJ", "WMT", "PG", "UNH", "MA", "HD", "DIS", "PYPL"
]

def _fetch_and_write_chunk(symbols, start_dt, end_dt, interval, write_api, influx_bucket, influx_org):
    """
    Hàm con: Tải và ghi một khối dữ liệu với khoảng thời gian và interval cụ thể.
    """
    for symbol in symbols:
        print(f"\n⬇️ Đang lấy dữ liệu '{symbol}' (Interval: {interval}) từ {start_dt.date()} đến {end_dt.date()}")
        try:
            data = yf.download(
                tickers=symbol, start=start_dt, end=end_dt, interval=interval,
                auto_adjust=True,
                progress=False,
                prepost=True  # THÊM DÒNG NÀY: Lấy cả dữ liệu trước và sau giờ giao dịch
            )
        except Exception as e:
            print(f"❌ Lỗi khi tải dữ liệu cho {symbol}: {e}")
            continue

        if data.empty:
            print(f"⚠️ Không có dữ liệu cho {symbol}")
            continue

        points = []
        for index, row in data.iterrows():
            # Fix FutureWarning của pandas
            open_price = float(row["Open"].iloc[0] if isinstance(row["Open"], pd.Series) else row["Open"])
            high_price = float(row["High"].iloc[0] if isinstance(row["High"], pd.Series) else row["High"])
            low_price = float(row["Low"].iloc[0] if isinstance(row["Low"], pd.Series) else row["Low"])
            close_price = float(row["Close"].iloc[0] if isinstance(row["Close"], pd.Series) else row["Close"])
            # Ensure `volume` is written as float to avoid InfluxDB field-type conflicts
            volume = float(row["Volume"].iloc[0] if isinstance(row["Volume"], pd.Series) else row["Volume"])
           
            point = Point(symbol) \
                .time(index.to_pydatetime(), WritePrecision.NS) \
                .field("open", open_price) \
                .field("high", high_price) \
                .field("low", low_price) \
                .field("close", close_price) \
                .field("volume", volume)
            points.append(point)

        if points:
            write_api.write(bucket=influx_bucket, org=influx_org, record=points)
            print(f"✅ Đã lưu {len(points)} bản ghi cho {symbol}")

def run_full_data_pipeline(symbols=SYMBOLS):
    """
    Hàm chính để điều phối việc lấy dữ liệu theo 2 giai đoạn.
    """
    influx = InfluxDBConnection()
    write_api = influx.get_client().write_api(write_options=SYNCHRONOUS)

    # --- BƯỚC 0: XÓA TOÀN BỘ DỮ LIỆU CŨ TRƯỚC KHI CẬP NHẬT ---
    print("--- BẮT ĐẦU BƯỚC 0: LÀM SẠCH DỮ LIỆU CŨ ---")
    influx.delete_all_data()

    # --- GIAI ĐOẠN 1: Lấy dữ liệu lịch sử theo NGÀY ---
    print("--- BẮT ĐẦU GIAI ĐOẠN 1: LẤY DỮ LIỆU LỊCH SỬ (THEO NGÀY) ---")
    start_dt_daily = datetime(2010, 1, 1, tzinfo=timezone.utc) 
    end_dt_daily = datetime(2025, 9, 15, tzinfo=timezone.utc) # yfinance sẽ lấy đến hết ngày 14/9
    _fetch_and_write_chunk(symbols, start_dt_daily, end_dt_daily, "1d", write_api, influx.bucket, influx.org)
    print("\n--- HOÀN THÀNH GIAI ĐOẠN 1 ---\n")

    # --- GIAI ĐOẠN 2: Lấy dữ liệu gần đây theo 5 PHÚT ---
    print("--- BẮT ĐẦU GIAI ĐOẠN 2: LẤY DỮ LIỆU GẦN ĐÂY (5 PHÚT) ---")
    start_dt_5min = datetime(2025, 9, 15, tzinfo=timezone.utc)
    end_dt_5min = datetime.now(timezone.utc) + timedelta(days=1)
    _fetch_and_write_chunk(symbols, start_dt_5min, end_dt_5min, "5m", write_api, influx.bucket, influx.org)
    print("\n--- HOÀN THÀNH GIAI ĐOẠN 2 ---")

    print("\n🎉🎉🎉 ĐÃ HOÀN TẤT TOÀN BỘ QUÁ TRÌNH LẤY DỮ LIỆU! 🎉🎉🎉")
    influx.close()


def run_incremental_update(symbols=SYMBOLS):
    """
    Hàm cập nhật dữ liệu INCREMENTAL - chỉ lấy dữ liệu mới từ timestamp cuối cùng đến hiện tại.
    Không xóa dữ liệu cũ.
    """
    influx = InfluxDBConnection()
    write_api = influx.get_client().write_api(write_options=SYNCHRONOUS)
    
    print("\n🔄 BẮT ĐẦU CẬP NHẬT DỮ LIỆU INCREMENTAL")
    print("="*70)
    
    now = datetime.now(timezone.utc)
    
    for symbol in symbols:
        print(f"\n📊 Đang kiểm tra {symbol}...")
        
        # Lấy timestamp mới nhất của symbol này trong InfluxDB
        latest_timestamp = influx.get_latest_timestamp(symbol)
        
        if latest_timestamp is None:
            print(f"⚠️ Không tìm thấy dữ liệu cũ cho {symbol}. Bỏ qua...")
            print(f"💡 Gợi ý: Nếu muốn tải dữ liệu từ đầu, sử dụng hàm run_full_data_pipeline()")
            continue
        
        # Chuyển đổi sang timezone-aware nếu cần
        if latest_timestamp.tzinfo is None:
            latest_timestamp = latest_timestamp.replace(tzinfo=timezone.utc)
        
        print(f"📅 Dữ liệu mới nhất: {latest_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        
        # Tính khoảng thời gian cần cập nhật
        start_dt = latest_timestamp + timedelta(minutes=5)  # Bắt đầu từ sau điểm dữ liệu cuối cùng
        end_dt = now + timedelta(days=1)  # Đến hiện tại + 1 ngày để đảm bảo lấy hết
        
        # Kiểm tra xem có cần cập nhật không
        if start_dt >= now:
            print(f"✅ Dữ liệu {symbol} đã được cập nhật, không cần lấy thêm.")
            continue
        
        print(f"⏰ Sẽ lấy dữ liệu từ {start_dt.strftime('%Y-%m-%d %H:%M:%S')} đến {now.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Lấy dữ liệu 5 phút cho khoảng thời gian cần cập nhật
        _fetch_and_write_chunk([symbol], start_dt, end_dt, "5m", write_api, influx.bucket, influx.org)
    
    print("\n" + "="*70)
    print("🎉 HOÀN TẤT CẬP NHẬT DỮ LIỆU INCREMENTAL")
    influx.close()

def load_historical_data_only(symbols=SYMBOLS, start_date=None, end_date=None):
    """
    Tải dữ liệu lịch sử (theo ngày) mà KHÔNG xóa dữ liệu hiện tại.
    Chỉ tải những ngày chưa có trong database.
    """
    influx = InfluxDBConnection()
    write_api = influx.get_client().write_api(write_options=SYNCHRONOUS)
    
    # Mặc định: từ 2010-01-01 đến 2025-11-07
    if start_date is None:
        start_date = datetime(2010, 1, 1, tzinfo=timezone.utc)
    if end_date is None:
        end_date = datetime(2025, 11, 7, tzinfo=timezone.utc)
    
    print(f"\n📥 BẮT ĐẦU TẢI DỮ LIỆU LỊCH SỬ (THEO NGÀY)")
    print(f"   Từ: {start_date.date()}")
    print(f"   Đến: {end_date.date()}")
    print("="*70)
    
    _fetch_and_write_chunk(symbols, start_date, end_date, "1d", write_api, influx.bucket, influx.org)
    
    print("\n✅ HOÀN THÀNH TẢI DỮ LIỆU LỊCH SỬ")
    influx.close()

# Giữ lại hàm cũ để tương thích nếu cần, nhưng bây giờ nó sẽ gọi pipeline mới
def fetch_and_store_stock_data():
    run_full_data_pipeline()
