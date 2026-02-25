from django.shortcuts import render
from django.http import JsonResponse
from .influxdb_client import InfluxDBConnection
import random
from datetime import datetime, timezone, timedelta 
from .fetch_data import fetch_and_store_stock_data, run_incremental_update 
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import numpy as np

# Technical Analysis Functions
def calculate_rsi(series, period=14):
    """Calculate RSI (Relative Strength Index)"""
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

def calculate_macd(series, fast=12, slow=26, signal=9):
    """Calculate MACD (Moving Average Convergence Divergence)"""
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return pd.DataFrame({
        'MACD_12_26_9': macd_line,
        'MACDs_12_26_9': signal_line,
        'MACDh_12_26_9': histogram
    })

def calculate_bbands(series, length=20, std=2):
    """Calculate Bollinger Bands"""
    sma = series.rolling(window=length).mean()
    rolling_std = series.rolling(window=length).std()
    upper = sma + (rolling_std * std)
    lower = sma - (rolling_std * std)
    return pd.DataFrame({
        'BBL_20_2.0': lower,
        'BBM_20_2.0': sma,
        'BBU_20_2.0': upper
    })

from .fetch_data import SYMBOLS # Import danh sách SYMBOLS từ fetch_data.py
# Khởi tạo kết nối InfluxDB
influx_client = InfluxDBConnection()

def test_influxdb(request):
    """
    View để ghi và đọc dữ liệu từ InfluxDB.
    """
    try:
        # 1. Ghi dữ liệu
        measurement_name = "sensor_data"
        temperature = random.uniform(20.0, 30.0)
        humidity = random.uniform(50.0, 70.0)
        
        fields = {
            "temperature": temperature,
            "humidity": humidity
        }
        tags = {
            "location": "room_1",
            "sensor_id": "SN001"
        }
        
        influx_client.write_data(measurement_name, fields, tags)
        
        # 2. Đọc dữ liệu (ví dụ: 10 bản ghi gần nhất)
        query = f'from(bucket: "{influx_client.bucket}") |> range(start: -1h) |> filter(fn: (r) => r._measurement == "{measurement_name}") |> limit(n: 10)'
        data = influx_client.query_data(query)
        
        return JsonResponse({"status": "success", "written_data": fields, "read_data": data})
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)

def save_stock_to_influx(request, symbol):
    influx = InfluxDBConnection()
    data = fetch_and_store_stock_data(symbol)

    for item in data:
        fields = {
            "open": item["open"],
            "high": item["high"],
            "low": item["low"],
            "close": item["close"],
            "volume": item["volume"]
        }
        tags = {"symbol": symbol}
        influx.write_data("stock_prices", fields, tags, time=item["time"])

    return JsonResponse({"message": f"Lưu dữ liệu {symbol} vào InfluxDB thành công!", "count": len(data)})

def get_stock_data(request, symbol):
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()

    query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: -7d)
      |> filter(fn: (r) => r["_measurement"] == "{symbol}")
      |> filter(fn: (r) => r["_field"] == "close")
      |> sort(columns: ["_time"])
    '''

    tables = query_api.query(query=query)
    result = []
    for table in tables:
        for record in table.records:
            result.append({
                "time": record.get_time().strftime("%Y-%m-%d %H:%M:%S"),
                "value": record.get_value()
            })

    influx.close()
    return JsonResponse(result, safe=False)
from django.http import HttpResponse
def update_stocks(request):
    """Cập nhật dữ liệu incremental - chỉ lấy dữ liệu mới từ timestamp cuối cùng đến hiện tại"""
    run_incremental_update()  # Chỉ lấy dữ liệu mới, không xóa dữ liệu cũ
    return render(request, "update_success.html")

def get_trend_conclusion(closes):
    """
    Hàm tính toán EMA và đưa ra kết luận xu hướng từ dữ liệu giá đóng cửa.
    Sử dụng pandas để tính toán hiệu quả.
    """
    if len(closes) < 26: # Cần ít nhất 26 điểm dữ liệu để tính EMA(26)
        return "Không đủ dữ liệu để phân tích xu hướng."

    series = pd.Series(closes)
    ema12 = series.ewm(span=12, adjust=False).mean()
    ema26 = series.ewm(span=26, adjust=False).mean()

    last_price = closes[-1]
    last_ema12 = ema12.iloc[-1]
    last_ema26 = ema26.iloc[-1]

    if last_price > last_ema12 and last_ema12 > last_ema26:
        return '<span class="text-success">🔼 Tăng mạnh (Giá > EMA-12 > EMA-26)</span>'
    elif last_price < last_ema12 and last_ema12 < last_ema26:
        return '<span class="text-danger">🔽 Giảm mạnh (Giá < EMA-12 < EMA-26)</span>'
    return '<span class="text-warning"> sideways Giằng co (Xu hướng không rõ ràng)</span>'

def chart_view(request, symbol):
    """View để hiển thị dữ liệu chi tiết 3 ngày gần nhất (5 phút/lần) với Technical Indicators."""
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # Lấy dữ liệu 3 ngày gần nhất
    query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: -3d)
      |> filter(fn: (r) => r._measurement == "{symbol}")
      |> filter(fn: (r) => r._field == "open" or r._field == "high" or r._field == "low" or r._field == "close" or r._field == "volume" or r._field == "Volume")
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''

    result = query_api.query(org=influx.org, query=query)
    
    # Chuẩn bị các list để chứa dữ liệu
    times, opens, highs, lows, closes, volumes = [], [], [], [], [], []

    for table in result:
        for record in table.records:
            # Kiểm tra xem record có đầy đủ fields không (hỗ trợ cả Volume và volume)
            has_required_fields = all(key in record.values for key in ['open', 'high', 'low', 'close'])
            has_volume = 'volume' in record.values or 'Volume' in record.values
            
            if has_required_fields and has_volume:
                times.append(record.get_time().isoformat())
                opens.append(record['open'])
                highs.append(record['high'])
                lows.append(record['low'])
                closes.append(record['close'])
                # Lấy volume hoặc Volume (ưu tiên volume chữ thường)
                volumes.append(record.values.get('volume', record.values.get('Volume', 0)))

    # Tạo DataFrame để tính toán technical indicators
    df = pd.DataFrame({
        'open': opens,
        'high': highs,
        'low': lows,
        'close': closes,
        'volume': volumes
    })
    
    # Tính toán RSI (14 periods)
    df['rsi'] = calculate_rsi(df['close'], period=14)
    
    # Tính toán MACD
    macd = calculate_macd(df['close'], fast=12, slow=26, signal=9)
    df['macd'] = macd['MACD_12_26_9']
    df['macd_signal'] = macd['MACDs_12_26_9']
    df['macd_hist'] = macd['MACDh_12_26_9']
    
    # Tính toán Bollinger Bands
    bbands = calculate_bbands(df['close'], length=20, std=2)
    df['bb_upper'] = bbands['BBU_20_2.0']
    df['bb_middle'] = bbands['BBM_20_2.0']
    df['bb_lower'] = bbands['BBL_20_2.0']
    
    # Convert to lists (handle NaN values)
    rsi_values = df['rsi'].fillna(0).tolist()
    macd_values = df['macd'].fillna(0).tolist()
    macd_signal_values = df['macd_signal'].fillna(0).tolist()
    macd_hist_values = df['macd_hist'].fillna(0).tolist()
    bb_upper_values = df['bb_upper'].fillna(0).tolist()
    bb_middle_values = df['bb_middle'].fillna(0).tolist()
    bb_lower_values = df['bb_lower'].fillna(0).tolist()

    # TÍNH TOÁN XU HƯỚNG Ở SERVER
    trend_conclusion = get_trend_conclusion(closes)

    influx.close()

    return render(request, "chart.html", {
        "symbol": symbol,
        "current_period": "3d",
        "times": times,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
        "trend_conclusion": trend_conclusion,
        # Technical Indicators
        "rsi_values": rsi_values,
        "macd_values": macd_values,
        "macd_signal_values": macd_signal_values,
        "macd_hist_values": macd_hist_values,
        "bb_upper_values": bb_upper_values,
        "bb_middle_values": bb_middle_values,
        "bb_lower_values": bb_lower_values,
    })

def chart_view_aggregated(request, symbol, period):
    """
    View để hiển thị dữ liệu tổng hợp theo ngày cho 7 ngày hoặc 30 ngày.
    period: '7d' hoặc '30d'
    """
    if period not in ['7d', '30d']:
        # Có thể chuyển hướng về trang lỗi hoặc trang mặc định
        return HttpResponse("Khoảng thời gian không hợp lệ.", status=400)

    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()

    # Sửa lỗi cú pháp Flux: Tổng hợp từng trường riêng biệt và join chúng lại.
    # Cách này đảm bảo cú pháp chính xác và logic rõ ràng.
    query = f'''
    data = from(bucket: "{influx.bucket}")
        |> range(start: -{period})
        |> filter(fn: (r) => r._measurement == "{symbol}")

    o = data |> filter(fn: (r) => r._field == "open") |> aggregateWindow(every: 1d, fn: first) |> set(key: "_field", value: "open")
    h = data |> filter(fn: (r) => r._field == "high") |> aggregateWindow(every: 1d, fn: max) |> set(key: "_field", value: "high")
    l = data |> filter(fn: (r) => r._field == "low") |> aggregateWindow(every: 1d, fn: min) |> set(key: "_field", value: "low")
    c = data |> filter(fn: (r) => r._field == "close") |> aggregateWindow(every: 1d, fn: last) |> set(key: "_field", value: "close")
    v = data |> filter(fn: (r) => r._field == "volume" or r._field == "Volume") |> aggregateWindow(every: 1d, fn: sum) |> set(key: "_field", value: "volume")

    union(tables: [o, h, l, c, v])
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''

    result = query_api.query(org=influx.org, query=query)
    
    times, opens, highs, lows, closes, volumes = [], [], [], [], [], []

    for table in result:
        for record in table.records:
            times.append(record.get_time().isoformat())
            # Sửa lỗi: Dùng cú pháp dictionary record['key'] để truy cập.
            opens.append(record['open'])
            highs.append(record['high'])
            lows.append(record['low'])
            closes.append(record['close'])
            volumes.append(record['volume'])

    influx.close()

    return render(request, "chart.html", {
        "symbol": symbol,
        "current_period": period, # Đánh dấu đây là view 7d hoặc 30d
        "times": times,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
    })

def linear_regression_view(request, symbol):
    """
    View API: Tính toán hồi quy tuyến tính và dự đoán giá.
    Trả về dữ liệu JSON cho client-side rendering.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()

    # 1. Lấy dữ liệu giá đóng cửa trong 3 ngày gần nhất
    query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: -3d)
      |> filter(fn: (r) => r._measurement == "{symbol}")
      |> filter(fn: (r) => r._field == "close")
      |> sort(columns: ["_time"])
    '''
    result = query_api.query(org=influx.org, query=query)
    
    times = []
    closes = []
    for table in result:
        for record in table.records:
            times.append(record.get_time()) # Giữ đối tượng datetime
            closes.append(record.get_value())

    influx.close()

    if len(closes) < 2:
        return JsonResponse({"error": "Không đủ dữ liệu để dự đoán"}, status=400)

    # 2. Thực hiện hồi quy tuyến tính
    x = np.arange(len(closes))
    y = np.array(closes)
    slope, intercept = np.polyfit(x, y, 1) # y = slope * x + intercept

    # 3. Tạo dữ liệu cho đường xu hướng
    regression_line = (slope * x + intercept).tolist()

    # 4. Dự đoán cho 24 điểm dữ liệu tiếp theo (2 giờ, 5 phút/điểm)
    last_index = len(closes) - 1
    future_indices = np.arange(last_index + 1, last_index + 25) # 24 điểm
    predicted_values = (slope * future_indices + intercept).tolist()

    # Tạo nhãn thời gian cho các điểm dự đoán
    last_time = times[-1]
    future_times = [last_time + timedelta(minutes=5 * i) for i in range(1, 25)]

    # Chuyển đổi tất cả thời gian sang chuỗi ISO để gửi đi
    iso_times = [t.isoformat() for t in times]
    iso_future_times = [t.isoformat() for t in future_times]

    return JsonResponse({
        "actual_times": iso_times,
        "actual_closes": closes,
        "regression_line": regression_line,
        "predicted_times": iso_future_times,
        "predicted_values": predicted_values,
    })

def stock_selection(request):
    return render(request, "home.html", {"symbols": SYMBOLS}) # Sử dụng SYMBOLS đã import

def home(request):
    """View mới để render trang index.html làm trang chủ."""
    return render(request, "index.html")

def chart_7d_view(request, symbol):
    """
    View mới: Hiển thị dữ liệu OHLCV trong 7 ngày gần nhất, tổng hợp theo ngày.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # Query tổng hợp dữ liệu OHLCV theo ngày cho 7 ngày gần nhất.
    query = f'''
    data = from(bucket: "{influx.bucket}")
        |> range(start: -7d)
        |> filter(fn: (r) => r._measurement == "{symbol}")

    o = data |> filter(fn: (r) => r._field == "open") |> aggregateWindow(every: 1d, fn: first, createEmpty: false) |> set(key: "_field", value: "open")
    h = data |> filter(fn: (r) => r._field == "high") |> aggregateWindow(every: 1d, fn: max, createEmpty: false) |> set(key: "_field", value: "high")
    l = data |> filter(fn: (r) => r._field == "low") |> aggregateWindow(every: 1d, fn: min, createEmpty: false) |> set(key: "_field", value: "low")
    c = data |> filter(fn: (r) => r._field == "close") |> aggregateWindow(every: 1d, fn: last, createEmpty: false) |> set(key: "_field", value: "close")
    v = data |> filter(fn: (r) => r._field == "volume" or r._field == "Volume") |> aggregateWindow(every: 1d, fn: sum, createEmpty: false) |> set(key: "_field", value: "volume")

    union(tables: [o, h, l, c, v])
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''

    result = query_api.query(org=influx.org, query=query)
    
    times, opens, highs, lows, closes, volumes = [], [], [], [], [], []

    for table in result:
        for record in table.records:
            times.append(record.get_time().isoformat())
            opens.append(record.values.get('open'))
            highs.append(record.values.get('high'))
            lows.append(record.values.get('low'))
            closes.append(record.values.get('close'))
            volumes.append(record.values.get('volume'))
    
    # --- THÊM LOGIC: Tính toán % thay đổi giữa giá mở và đóng cửa ---
    percent_changes = []
    for i in range(len(opens)):
        o = opens[i]
        c = closes[i]
        if o is not None and c is not None and o > 0:
            change = ((c - o) / o) * 100
            percent_changes.append(round(change, 2)) # Làm tròn đến 2 chữ số thập phân
        else:
            percent_changes.append(None) # Nếu thiếu dữ liệu thì để là null
    
    influx.close()
    
    return render(request, "chart_7d.html", {
        "symbol": symbol,
        "times": times,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
        "percent_changes": percent_changes, # Truyền dữ liệu mới vào template
    })

def chart_30d_view(request, symbol):
    """
    View mới: Hiển thị dữ liệu OHLCV trong 30 ngày gần nhất, tổng hợp theo ngày.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # Query tổng hợp dữ liệu OHLCV theo ngày cho 30 ngày gần nhất.
    query = f'''
    data = from(bucket: "{influx.bucket}")
        |> range(start: -30d)
        |> filter(fn: (r) => r._measurement == "{symbol}")

    o = data |> filter(fn: (r) => r._field == "open") |> aggregateWindow(every: 1d, fn: first, createEmpty: false) |> set(key: "_field", value: "open")
    h = data |> filter(fn: (r) => r._field == "high") |> aggregateWindow(every: 1d, fn: max, createEmpty: false) |> set(key: "_field", value: "high")
    l = data |> filter(fn: (r) => r._field == "low") |> aggregateWindow(every: 1d, fn: min, createEmpty: false) |> set(key: "_field", value: "low")
    c = data |> filter(fn: (r) => r._field == "close") |> aggregateWindow(every: 1d, fn: last, createEmpty: false) |> set(key: "_field", value: "close")
    v = data |> filter(fn: (r) => r._field == "volume" or r._field == "Volume") |> aggregateWindow(every: 1d, fn: sum, createEmpty: false) |> set(key: "_field", value: "volume")

    union(tables: [o, h, l, c, v])
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''

    result = query_api.query(org=influx.org, query=query)
    
    times, opens, highs, lows, closes, volumes = [], [], [], [], [], []

    for table in result:
        for record in table.records:
            times.append(record.get_time().isoformat())
            opens.append(record['open'])
            highs.append(record['high'])
            lows.append(record['low'])
            closes.append(record['close'])
            volumes.append(record['volume'])
    
    # --- THÊM LOGIC: Tính toán % thay đổi giữa giá mở và đóng cửa ---
    percent_changes = []
    for i in range(len(opens)):
        o = opens[i]
        c = closes[i]
        if o is not None and c is not None and o > 0:
            change = ((c - o) / o) * 100
            percent_changes.append(round(change, 2))
        else:
            percent_changes.append(None)
            
    # --- LOGIC ĐƯỢC DI CHUYỂN: Query for monthly volume ---
    monthly_volume_query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: 0) // Lấy toàn bộ dữ liệu lịch sử
      |> filter(fn: (r) => r._measurement == "{symbol}")
      |> filter(fn: (r) => r._field == "volume" or r._field == "Volume")
      |> aggregateWindow(every: 1mo, fn: sum, createEmpty: false)
      |> sort(columns: ["_time"])
    '''
    monthly_volume_result = query_api.query(org=influx.org, query=monthly_volume_query)

    monthly_times = []
    monthly_volumes = []
    for table in monthly_volume_result:
        for record in table.records:
            monthly_times.append(record.get_time().isoformat())
            monthly_volumes.append(record.get_value())

    # --- PHÂN TÍCH MỚI: Tìm tháng giao dịch sôi động nhất (trung bình) ---
    monthly_analysis_query = f'''
    import "date"
    from(bucket: "{influx.bucket}")
      |> range(start: 0)
      |> filter(fn: (r) => r._measurement == "{symbol}")
      |> filter(fn: (r) => r._field == "volume" or r._field == "Volume")
      |> map(fn: (r) => ({{ r with month: date.month(t: r._time) }}))
      |> group(columns: ["month"])
      |> mean(column: "_value")
      |> group()
      |> sort(columns: ["_value"], desc: false)
    '''
    analysis_result = query_api.query(org=influx.org, query=monthly_analysis_query)
    
    best_month_conclusion = "Không đủ dữ liệu để phân tích."
    worst_month_conclusion = "Không đủ dữ liệu để phân tích."

    if analysis_result and analysis_result[0].records:
        # Lấy tháng có volume trung bình thấp nhất (đầu tiên sau khi sort asc)
        min_record = analysis_result[0].records[0]
        worst_month_conclusion = (
            f"Tháng {min_record['month']} thường có khối lượng giao dịch thấp nhất, "
            f"trung bình đạt {int(min_record.get_value()):,d}."
        )

        # Lấy tháng có volume trung bình cao nhất (cuối cùng sau khi sort asc)
        max_record = analysis_result[0].records[-1]
        best_month_conclusion = (
            f"Tháng {max_record['month']} thường có khối lượng giao dịch cao nhất, "
            f"trung bình đạt {int(max_record.get_value()):,d}."
        )
            
    influx.close()

    return render(request, "chart_30d.html", {
        "symbol": symbol,
        "times": times,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
        "percent_changes": percent_changes, # Truyền dữ liệu mới vào template
        "monthly_times": monthly_times, # Dữ liệu thời gian hàng tháng
        "monthly_volumes": monthly_volumes, # Dữ liệu khối lượng hàng tháng
        "best_month_conclusion": best_month_conclusion, # Kết luận tháng tốt nhất
        "worst_month_conclusion": worst_month_conclusion, # Kết luận tháng tệ nhất
    })

def chart_year_view(request, symbol):
    """
    View mới: Hiển thị dữ liệu OHLCV theo năm và dự đoán 2 năm tới.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # 1. Query tổng hợp dữ liệu OHLCV theo năm từ toàn bộ lịch sử.
    query = f'''
    data = from(bucket: "{influx.bucket}")
        |> range(start: 0)
        |> filter(fn: (r) => r._measurement == "{symbol}")

    o = data |> filter(fn: (r) => r._field == "open") |> aggregateWindow(every: 1y, fn: first, createEmpty: false) |> set(key: "_field", value: "open")
    h = data |> filter(fn: (r) => r._field == "high") |> aggregateWindow(every: 1y, fn: max, createEmpty: false) |> set(key: "_field", value: "high")
    l = data |> filter(fn: (r) => r._field == "low") |> aggregateWindow(every: 1y, fn: min, createEmpty: false) |> set(key: "_field", value: "low")
    c = data |> filter(fn: (r) => r._field == "close") |> aggregateWindow(every: 1y, fn: last, createEmpty: false) |> set(key: "_field", value: "close")
    v = data |> filter(fn: (r) => r._field == "volume" or r._field == "Volume") |> aggregateWindow(every: 1y, fn: sum, createEmpty: false) |> set(key: "_field", value: "volume")

    union(tables: [o, h, l, c, v])
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''

    result = query_api.query(org=influx.org, query=query)
    
    # 2. Xử lý dữ liệu cho biểu đồ lịch sử
    times, opens, highs, lows, closes, volumes = [], [], [], [], [], []
    pred_times_dt = [] # Giữ đối tượng datetime cho hồi quy

    for table in result:
        for record in table.records:
            dt_object = record.get_time()
            times.append(dt_object.isoformat())
            pred_times_dt.append(dt_object)
            opens.append(record.values.get('open'))
            highs.append(record.values.get('high'))
            lows.append(record.values.get('low'))
            closes.append(record.values.get('close'))
            volumes.append(record.values.get('volume'))
    
    percent_changes = []
    for i in range(len(opens)):
        o = opens[i]
        c = closes[i]
        if o is not None and c is not None and o > 0:
            change = ((c - o) / o) * 100
            percent_changes.append(round(change, 2))
        else:
            percent_changes.append(None)

    # 3. Thực hiện hồi quy tuyến tính để dự đoán 2 năm
    pred_regression_line, pred_predicted_times, pred_predicted_values = [], [], []
    if len(closes) >= 2:
        x = np.arange(len(closes))
        y = np.array(closes)
        slope, intercept = np.polyfit(x, y, 1)
        
        pred_regression_line = (slope * x + intercept).tolist()

        last_index = len(closes) - 1
        future_indices = np.arange(last_index + 1, last_index + 3) # 2 năm tiếp theo
        pred_predicted_values = (slope * future_indices + intercept).tolist()

        last_time = pred_times_dt[-1]
        future_times_dt = [last_time.replace(year=last_time.year + i) for i in range(1, 3)]
        pred_predicted_times = [t.isoformat() for t in future_times_dt]

    influx.close()
    
    return render(request, "chart_year.html", {
        "symbol": symbol,
        # Dữ liệu cho biểu đồ 1
        "times": times,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
        "percent_changes": percent_changes,
        # Dữ liệu cho biểu đồ 2 (dự đoán)
        "pred_actual_times": times,
        "pred_actual_closes": closes,
        "pred_regression_line": pred_regression_line,
        "pred_predicted_times": pred_predicted_times,
        "pred_predicted_values": pred_predicted_values,
    })

def volume_by_hour_view(request, symbol):
    """
    View mới: Tổng hợp khối lượng giao dịch theo giờ trong 3 ngày gần nhất
    và trả về dữ liệu dưới dạng JSON.
    """
    # --- LOGIC MỚI ---
    # Tổng hợp khối lượng giao dịch theo khung giờ trong ngày (ví dụ: 09:30, 09:35...)
    # trên TOÀN BỘ lịch sử dữ liệu.
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()

    # Query tổng hợp volume theo giờ và phút trong ngày.
    query = f'''
    import "timezone"
    import "date" 
    option location = timezone.location(name: "America/New_York")

    from(bucket: "{influx.bucket}")
      // SỬA LỖI: Chỉ phân tích trên dữ liệu có độ chi tiết 5 phút.
      // Bỏ qua dữ liệu hàng ngày cũ để tránh sai lệch kết quả.
      |> range(start: 2025-09-15T00:00:00Z)
      |> filter(fn: (r) => r._measurement == "{symbol}")
      |> filter(fn: (r) => r._field == "volume" or r._field == "Volume")
      // Tạo cột mới chứa giờ và phút để nhóm
      |> map(fn: (r) => ({{ r with 
            hour: date.hour(t: r._time, location: location),
            minute: date.minute(t: r._time, location: location)
         }}))
      // Nhóm theo giờ và phút
      |> group(columns: ["hour", "minute"])
      // Tính tổng volume cho mỗi nhóm
      |> sum(column: "_value")
      // Bỏ nhóm để sắp xếp toàn bộ kết quả
      |> group()
      |> sort(columns: ["hour", "minute"])
    '''

    result = query_api.query(org=influx.org, query=query)
    
    time_slots = []
    aggregated_volumes = []
    
    max_volume = -1
    min_volume = float('inf')
    max_volume_slot = ""
    min_volume_slot = ""

    for table in result:
        for record in table.records:
            # Tạo nhãn thời gian dạng "HH:MM"
            time_label = f"{record['hour']:02d}:{record['minute']:02d}"
            volume = record.get_value()

            time_slots.append(time_label)
            aggregated_volumes.append(volume)

            if volume > max_volume:
                max_volume = volume
                max_volume_slot = time_label
            
            if volume < min_volume:
                min_volume = volume
                min_volume_slot = time_label

    influx.close()

    return JsonResponse({
        # Đổi tên key để phù hợp với logic mới
        "hourly_times": time_slots, # Vẫn dùng tên cũ để frontend không phải sửa
        "hourly_volumes": aggregated_volumes,
        "max_volume_hour": max_volume_slot, # Vẫn dùng tên cũ
        "max_volume": max_volume,
        "min_volume_hour": min_volume_slot, # Vẫn dùng tên cũ
        "min_volume": min_volume,
    })

def multivariate_prediction_view(request, symbol):
    """
    View API: Dự đoán giá đóng cửa cho 7 ngày tiếp theo dựa trên
    hồi quy tuyến tính đa biến (open, close, volume).
    Sử dụng toàn bộ dữ liệu lịch sử.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()

    # 1. Query toàn bộ dữ liệu lịch sử, tổng hợp theo ngày
    # SỬA LỖI: Thay thế join() bằng pivot() để tránh lỗi "joins must only have two parents"
    query = f'''
    data = from(bucket: "{influx.bucket}")
        |> range(start: 0)
        |> filter(fn: (r) => r._measurement == "{symbol}")
        |> filter(fn: (r) => r._field == "open" or r._field == "close" or r._field == "volume" or r._field == "Volume")

    o = data |> filter(fn: (r) => r._field == "open") |> aggregateWindow(every: 1d, fn: first, createEmpty: false) |> set(key: "_field", value: "open")
    c = data |> filter(fn: (r) => r._field == "close") |> aggregateWindow(every: 1d, fn: last, createEmpty: false) |> set(key: "_field", value: "close")
    v = data |> filter(fn: (r) => r._field == "volume" or r._field == "Volume") |> aggregateWindow(every: 1d, fn: sum, createEmpty: false) |> set(key: "_field", value: "volume")

    union(tables: [o, c, v])
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''
    
    try:
        df = query_api.query_data_frame(org=influx.org, query=query)
        if df.empty or len(df) < 2:
            return JsonResponse({"error": "Không đủ dữ liệu lịch sử để dự đoán."}, status=400)

        # 2. Chuẩn bị dữ liệu cho model
        # Features (X): open, close, volume của ngày hôm nay
        # Target (y): close của ngày mai
        df['target'] = df['close'].shift(-1)
        df = df.dropna() # Bỏ dòng cuối cùng vì không có target

        features = ['open', 'close', 'volume']
        X = df[features]
        y = df['target']

        if len(X) < 2:
             return JsonResponse({"error": "Không đủ dữ liệu sau khi xử lý để dự đoán."}, status=400)

        # 3. Huấn luyện mô hình
        model = LinearRegression()
        model.fit(X, y)

        # 4. Dự đoán lặp lại cho 7 ngày tiếp theo
        last_features = X.iloc[[-1]].values # Lấy dòng cuối cùng làm điểm bắt đầu
        last_time = df['_time'].iloc[-1]
        
        predictions = []
        predicted_times = []

        for i in range(7):
            # Dự đoán giá đóng cửa cho ngày tiếp theo
            next_close_pred = model.predict(last_features)[0]
            predictions.append(next_close_pred)
            
            # Tạo ngày tiếp theo
            next_day_time = last_time + pd.Timedelta(days=i + 1)
            predicted_times.append(next_day_time.isoformat())

            # Cập nhật features cho lần dự đoán sau
            # Giả định: open ngày mai = close hôm nay, volume = volume hôm nay
            last_features = np.array([[last_features[0][1], next_close_pred, last_features[0][2]]])

        return JsonResponse({"predicted_times": predicted_times, "predicted_values": predictions})
    finally:
        influx.close()

def compare_all_stocks_view(request):
    """
    View mới: Lấy giá đóng cửa của tất cả các mã cổ phiếu trong 30 ngày gần nhất
    để so sánh trên cùng một biểu đồ.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # Danh sách các mã cổ phiếu để query
    symbols_filter = ' or '.join([f'r._measurement == "{s}"' for s in SYMBOLS])

    # Query lấy giá đóng cửa, tổng hợp theo ngày, cho tất cả mã trong 30 ngày
    query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: -30d)
      |> filter(fn: (r) => {symbols_filter})
      |> filter(fn: (r) => r._field == "close")
      |> aggregateWindow(every: 1d, fn: last, createEmpty: false)
      |> yield(name: "last")
    '''

    result = query_api.query(org=influx.org, query=query)
    
    # Xử lý dữ liệu để phù hợp với Chart.js
    all_data = {}
    all_dates = set()

    for table in result:
        symbol = table.records[0].get_measurement()
        if symbol not in all_data:
            all_data[symbol] = {}
        for record in table.records:
            date_str = record.get_time().strftime('%Y-%m-%d')
            all_data[symbol][date_str] = record.get_value()
            all_dates.add(date_str)

    sorted_dates = sorted(list(all_dates))
    
    datasets = []
    for symbol, date_prices in all_data.items():
        # Tạo mảng dữ liệu, điền null nếu ngày đó không có giá
        price_data = [date_prices.get(date) for date in sorted_dates]
        datasets.append({
            "label": symbol,
            "data": price_data,
        })

    # --- PHÂN TÍCH MỚI: Dữ liệu theo năm ---
    yearly_query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: 0)
      |> filter(fn: (r) => {symbols_filter})
      |> filter(fn: (r) => r._field == "close")
      |> aggregateWindow(every: 1y, fn: last, createEmpty: false)
      |> yield(name: "last_yearly")
    '''
    yearly_result = query_api.query(org=influx.org, query=yearly_query)

    yearly_all_data = {}
    yearly_all_years = set()

    for table in yearly_result:
        symbol = table.records[0].get_measurement()
        if symbol not in yearly_all_data:
            yearly_all_data[symbol] = {}
        for record in table.records:
            year_str = record.get_time().strftime('%Y')
            yearly_all_data[symbol][year_str] = record.get_value()
            yearly_all_years.add(year_str)

    sorted_years = sorted(list(yearly_all_years))
    
    yearly_datasets = []
    for symbol, year_prices in yearly_all_data.items():
        price_data_yearly = [year_prices.get(year) for year in sorted_years]
        yearly_datasets.append({
            "label": symbol,
            "data": price_data_yearly,
        })

    influx.close()

    return render(request, "compare_all.html", {
        "labels_30d": sorted_dates,
        "datasets_30d": datasets,
        "labels_yearly": sorted_years,
        "datasets_yearly": yearly_datasets,
    })

def get_total_records_count(request):
    """
    View API: Đếm và trả về tổng số điểm dữ liệu (records) trong InfluxDB.
    Mỗi điểm dữ liệu (ví dụ: một hàng lúc 10:05) chứa nhiều trường (open, close,...)
    nhưng được tính là một "record" trong ngữ cảnh này.
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()

    # Query để đếm tổng số bản ghi (điểm thời gian)
    # 1. Tạo một bộ lọc để chỉ lấy các measurements là các mã cổ phiếu.
    # 2. Lấy tất cả dữ liệu từ bucket khớp với bộ lọc trên.
    # 3. Chỉ lấy một trường bất kỳ (ví dụ: "close") để tránh đếm lặp.
    # 4. Đếm số lượng hàng.
    symbols_filter = ' or '.join([f'r._measurement == "{s}"' for s in SYMBOLS])

    query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: 0)
      |> filter(fn: (r) => {symbols_filter})
      |> filter(fn: (r) => r["_field"] == "close")
      |> count()
    '''

    total_count = 0
    try:
        result = query_api.query(org=influx.org, query=query)
        if result and result[0].records:
            # Kết quả count() nằm trong cột "_value" của bản ghi đầu tiên
            total_count = result[0].records[0].get_value()
    except Exception as e:
        return JsonResponse({"error": f"Lỗi khi truy vấn InfluxDB: {str(e)}"}, status=500)
    finally:
        influx.close()

    return JsonResponse({"total_records": total_count, "formatted_total": f"{total_count:,}"})

def dashboard_view(request):
    """
    Dashboard tổng quan với Top Gainers/Losers, Market Summary và Heat Map
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # Lấy giá đóng cửa mới nhất và giá đóng cửa 1 ngày trước cho mỗi symbol
    stocks_data = []
    
    for symbol in SYMBOLS:
        # Query lấy 2 giá đóng cửa gần nhất
        query = f'''
        from(bucket: "{influx.bucket}")
          |> range(start: -2d)
          |> filter(fn: (r) => r._measurement == "{symbol}")
          |> filter(fn: (r) => r._field == "close")
          |> sort(columns: ["_time"], desc: true)
          |> limit(n: 2)
        '''
        
        try:
            result = query_api.query(org=influx.org, query=query)
            prices = []
            for table in result:
                for record in table.records:
                    prices.append(record.get_value())
            
            if len(prices) >= 2:
                current_price = prices[0]
                previous_price = prices[1]
                change = current_price - previous_price
                change_percent = (change / previous_price) * 100
                
                # Tính toán màu sắc cho heatmap (opacity từ 0.3 đến 1.0)
                abs_change = abs(change_percent)
                opacity = min(0.3 + (abs_change / 10) * 0.7, 1.0)  # Scale từ 0.3 đến 1.0
                
                if change_percent > 0:
                    bg_color = f"rgba(16, 185, 129, {opacity})"  # Green
                else:
                    bg_color = f"rgba(239, 68, 68, {opacity})"  # Red
                
                stocks_data.append({
                    'symbol': symbol,
                    'current_price': round(current_price, 2),
                    'previous_price': round(previous_price, 2),
                    'change': round(change, 2),
                    'change_percent': round(change_percent, 2),
                    'bg_color': bg_color
                })
        except Exception as e:
            print(f"Error fetching data for {symbol}: {e}")
            continue
    
    # Sắp xếp để lấy Top Gainers và Losers
    stocks_data_sorted = sorted(stocks_data, key=lambda x: x['change_percent'], reverse=True)
    top_gainers = stocks_data_sorted[:5]
    top_losers = stocks_data_sorted[-5:][::-1]  # Đảo ngược để losers xuất hiện từ thấp nhất
    
    # Tính Market Summary
    total_stocks = len(stocks_data)
    gainers_count = len([s for s in stocks_data if s['change_percent'] > 0])
    losers_count = len([s for s in stocks_data if s['change_percent'] < 0])
    avg_change = round(sum([s['change_percent'] for s in stocks_data]) / total_stocks, 2) if total_stocks > 0 else 0
    
    # Tính tổng volume trong 24h
    symbols_filter = ' or '.join([f'r._measurement == "{s}"' for s in SYMBOLS])
    volume_query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: -1d)
      |> filter(fn: (r) => {symbols_filter})
      |> filter(fn: (r) => r._field == "volume" or r._field == "Volume")
      |> sum()
    '''
    
    total_volume = 0
    try:
        result = query_api.query(org=influx.org, query=volume_query)
        if result and result[0].records:
            total_volume = int(result[0].records[0].get_value())
    except:
        pass
    
    influx.close()
    
    context = {
        'top_gainers': top_gainers,
        'top_losers': top_losers,
        'all_stocks': stocks_data_sorted,
        'market_summary': {
            'total_stocks': total_stocks,
            'gainers_count': gainers_count,
            'losers_count': losers_count,
            'avg_change': avg_change,
            'total_volume': f"{total_volume:,}"
        }
    }
    
    return render(request, "dashboard.html", context)

def ml_prediction_view(request, symbol):
    """
    View mới: So sánh Linear Regression vs Random Forest + Backtesting
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    # Lấy dữ liệu 30 ngày để training (nhiều data hơn)
    query = f'''
    from(bucket: "{influx.bucket}")
      |> range(start: -30d)
      |> filter(fn: (r) => r._measurement == "{symbol}")
      |> filter(fn: (r) => r._field == "open" or r._field == "high" or r._field == "low" or r._field == "close" or r._field == "volume" or r._field == "Volume")
      |> pivot(rowKey:["_time"], columnKey: ["_field"], valueColumn: "_value")
      |> sort(columns: ["_time"])
    '''
    
    result = query_api.query(org=influx.org, query=query)
    
    times, opens, highs, lows, closes, volumes = [], [], [], [], [], []
    for table in result:
        for record in table.records:
            times.append(record.get_time())
            opens.append(record['open'])
            highs.append(record['high'])
            lows.append(record['low'])
            closes.append(record['close'])
            # Lấy volume hoặc Volume (ưu tiên volume chữ thường)
            volumes.append(record.values.get('volume', record.values.get('Volume', 0)))
    
    influx.close()
    
    if len(closes) < 40:
        return JsonResponse({"error": f"Không đủ dữ liệu (cần ít nhất 40 điểm, hiện có {len(closes)})"}, status=400)
    
    # Tạo DataFrame và tính features
    df = pd.DataFrame({
        'open': opens,
        'high': highs,
        'low': lows,
        'close': closes,
        'volume': volumes
    })
    
    # Thêm technical indicators làm features
    df['rsi'] = calculate_rsi(df['close'], period=14)
    macd = calculate_macd(df['close'], fast=12, slow=26, signal=9)
    df['macd'] = macd['MACD_12_26_9']
    df['ma_7'] = df['close'].rolling(window=7).mean()
    df['ma_30'] = df['close'].rolling(window=30).mean()
    df['price_change'] = df['close'].pct_change()
    
    # Target: Giá ngày mai
    df['target'] = df['close'].shift(-1)
    
    # Loại bỏ NaN
    df = df.dropna()
    
    if len(df) < 20:
        return JsonResponse({"error": f"Không đủ dữ liệu sau khi xử lý (cần ít nhất 20, hiện có {len(df)})"}, status=400)
    
    # Chuẩn bị features và target
    feature_cols = ['open', 'high', 'low', 'close', 'volume', 'rsi', 'macd', 'ma_7', 'ma_30', 'price_change']
    X = df[feature_cols].values
    y = df['target'].values
    
    # Split data: 80% train, 20% test
    train_size = int(len(X) * 0.8)
    X_train, X_test = X[:train_size], X[train_size:]
    y_train, y_test = y[:train_size], y[train_size:]
    
    # Model 1: Linear Regression
    lr_model = LinearRegression()
    lr_model.fit(X_train, y_train)
    lr_pred = lr_model.predict(X_test)
    
    lr_mae = mean_absolute_error(y_test, lr_pred)
    lr_rmse = np.sqrt(mean_squared_error(y_test, lr_pred))
    lr_r2 = r2_score(y_test, lr_pred)
    
    # Model 2: Random Forest
    rf_model = RandomForestRegressor(n_estimators=100, max_depth=10, random_state=42)
    rf_model.fit(X_train, y_train)
    rf_pred = rf_model.predict(X_test)
    
    rf_mae = mean_absolute_error(y_test, rf_pred)
    rf_rmse = np.sqrt(mean_squared_error(y_test, rf_pred))
    rf_r2 = r2_score(y_test, rf_pred)
    
    # Feature Importance
    feature_importance = dict(zip(feature_cols, rf_model.feature_importances_))
    sorted_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)
    
    # Backtesting: Chiến lược "Mua khi dự đoán tăng >0.2% (linh hoạt hơn)"
    test_df = df.iloc[train_size:].copy()
    test_df['rf_prediction'] = rf_pred
    test_df['predicted_change'] = (rf_pred - test_df['close'].values) / test_df['close'].values * 100
    
    # Tín hiệu: Mua nếu dự đoán tăng >0.2%, giữ 1 ngày (hoặc top 30% predictions cao nhất)
    threshold = 0.2  # Giảm từ 1% xuống 0.2%
    test_df['signal'] = test_df['predicted_change'] > threshold
    
    # Nếu không có signal nào, lấy top 30% cao nhất
    if test_df['signal'].sum() == 0:
        top_n = max(1, int(len(test_df) * 0.3))
        test_df = test_df.sort_values('predicted_change', ascending=False)
        test_df['signal'] = False
        test_df.iloc[:top_n, test_df.columns.get_loc('signal')] = True
        test_df = test_df.sort_index()
    
    test_df['actual_return'] = test_df['target'] / test_df['close'] - 1
    
    # Tính P&L
    trades = test_df[test_df['signal'] == True]
    if len(trades) > 0:
        total_return = (trades['actual_return'] + 1).prod() - 1
        win_trades = len(trades[trades['actual_return'] > 0])
        total_trades = len(trades)
        win_rate = win_trades / total_trades * 100
    else:
        total_return = 0
        win_trades = 0
        total_trades = 0
        win_rate = 0
    
    # Dự đoán giá tiếp theo
    latest_features = X[-1].reshape(1, -1)
    lr_next_price = float(lr_model.predict(latest_features)[0])
    rf_next_price = float(rf_model.predict(latest_features)[0])
    
    return JsonResponse({
        "symbol": symbol,
        "data_points": len(df),
        "train_size": train_size,
        "test_size": len(X_test),
        "linear_regression": {
            "mae": round(lr_mae, 2),
            "rmse": round(lr_rmse, 2),
            "r2_score": round(lr_r2, 3),
            "next_prediction": round(lr_next_price, 2)
        },
        "random_forest": {
            "mae": round(rf_mae, 2),
            "rmse": round(rf_rmse, 2),
            "r2_score": round(rf_r2, 3),
            "next_prediction": round(rf_next_price, 2),
            "feature_importance": [{"feature": k, "importance": round(v, 3)} for k, v in sorted_features]
        },
        "backtesting": {
            "strategy": "Mua khi dự đoán tăng >0.2%, giữ 1 ngày (hoặc top 30% dự đoán tốt nhất)",
            "total_trades": total_trades,
            "winning_trades": win_trades,
            "win_rate": round(win_rate, 1),
            "total_return_pct": round(total_return * 100, 2)
        },
        "comparison": {
            "mae_improvement": round((lr_mae - rf_mae) / lr_mae * 100, 1),
            "rmse_improvement": round((lr_rmse - rf_rmse) / lr_rmse * 100, 1),
            "winner": "Random Forest" if rf_mae < lr_mae else "Linear Regression"
        }
    })

def ml_page_view(request, symbol):
    """Render HTML page for ML prediction"""
    return render(request, "ml_predict.html", {"symbol": symbol})

def data_quality_view(request):
    """
    Data Quality Dashboard: Hiển thị thống kê, missing data, outliers
    """
    influx = InfluxDBConnection()
    query_api = influx.get_client().query_api()
    
    stats = []
    
    for symbol in SYMBOLS:
        # Query để lấy thống kê cơ bản
        query = f'''
        from(bucket: "{influx.bucket}")
          |> range(start: -7d)
          |> filter(fn: (r) => r._measurement == "{symbol}")
          |> filter(fn: (r) => r._field == "close")
          |> sort(columns: ["_time"])
        '''
        
        try:
            result = query_api.query(org=influx.org, query=query)
            
            times = []
            closes = []
            for table in result:
                for record in table.records:
                    times.append(record.get_time())
                    closes.append(record.get_value())
            
            if len(closes) > 0:
                # Tính toán thống kê
                total_records = len(closes)
                latest_update = times[-1] if times else None
                min_price = min(closes)
                max_price = max(closes)
                avg_price = sum(closes) / len(closes)
                
                # Kiểm tra missing data (gap > 2 hours)
                missing_count = 0
                if len(times) > 1:
                    for i in range(1, len(times)):
                        time_diff = (times[i] - times[i-1]).total_seconds() / 3600
                        if time_diff > 2:  # Gap > 2 hours
                            missing_count += 1
                
                # Kiểm tra outliers (giá thay đổi > 20% trong 1 record)
                outlier_count = 0
                if len(closes) > 1:
                    for i in range(1, len(closes)):
                        change = abs((closes[i] - closes[i-1]) / closes[i-1])
                        if change > 0.2:  # 20% change
                            outlier_count += 1
                
                # Tính completeness (so với expected records - 5 min interval trong 7 days)
                expected_records = 7 * 24 * 12  # 7 days * 24 hours * 12 records/hour
                completeness = (total_records / expected_records) * 100
                
                stats.append({
                    'symbol': symbol,
                    'total_records': total_records,
                    'latest_update': latest_update.strftime('%Y-%m-%d %H:%M:%S') if latest_update else 'N/A',
                    'min_price': round(min_price, 2),
                    'max_price': round(max_price, 2),
                    'avg_price': round(avg_price, 2),
                    'missing_gaps': missing_count,
                    'outliers': outlier_count,
                    'completeness': round(completeness, 1),
                    'quality_score': round((100 - (missing_count * 2) - (outlier_count * 5)), 1)
                })
            else:
                stats.append({
                    'symbol': symbol,
                    'total_records': 0,
                    'latest_update': 'No Data',
                    'min_price': 0,
                    'max_price': 0,
                    'avg_price': 0,
                    'missing_gaps': 0,
                    'outliers': 0,
                    'completeness': 0,
                    'quality_score': 0
                })
        except Exception as e:
            print(f"Error processing {symbol}: {e}")
            stats.append({
                'symbol': symbol,
                'total_records': 0,
                'latest_update': 'Error',
                'min_price': 0,
                'max_price': 0,
                'avg_price': 0,
                'missing_gaps': 0,
                'outliers': 0,
                'completeness': 0,
                'quality_score': 0
            })
    
    influx.close()
    
    # Tổng hợp thống kê
    total_records_all = sum([s['total_records'] for s in stats])
    avg_completeness = sum([s['completeness'] for s in stats]) / len(stats) if stats else 0
    total_missing = sum([s['missing_gaps'] for s in stats])
    total_outliers = sum([s['outliers'] for s in stats])
    
    # Sắp xếp theo quality score
    stats_sorted = sorted(stats, key=lambda x: x['quality_score'], reverse=True)
    
    context = {
        'stocks': stats_sorted,
        'summary': {
            'total_records': total_records_all,
            'avg_completeness': round(avg_completeness, 1),
            'total_missing': total_missing,
            'total_outliers': total_outliers,
            'total_symbols': len(SYMBOLS)
        }
    }
    
    return render(request, "data_quality.html", context)


# ==================== DATA MANAGEMENT APIs ====================

def data_management_view(request):
    """Trang quản lý dữ liệu"""
    return render(request, "data_management.html")


def check_data_status(request):
    """API: Kiểm tra trạng thái dữ liệu trong InfluxDB"""
    try:
        influx = InfluxDBConnection()
        query_api = influx.get_client().query_api()
        
        # Query để lấy thông tin dữ liệu AAPL
        query = f'''
        from(bucket: "{influx.bucket}")
          |> range(start: -100y)
          |> filter(fn: (r) => r._measurement == "AAPL")
          |> filter(fn: (r) => r._field == "close")
          |> group()
        '''
        
        result = query_api.query(org=influx.org, query=query)
        
        times = []
        for table in result:
            for record in table.records:
                times.append(record.get_time())
        
        if times:
            return JsonResponse({
                'status': 'success',
                'oldest_date': str(min(times)),
                'newest_date': str(max(times)),
                'total_records': len(times)
            })
        else:
            return JsonResponse({
                'status': 'no_data',
                'message': 'Không có dữ liệu'
            })
            
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)


from django.http import StreamingHttpResponse
import json
import time

def load_historical_data_api(request):
    """API: Tải dữ liệu lịch sử (streaming response)"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    def event_stream():
        from .fetch_data import load_historical_data_only, SYMBOLS
        from datetime import datetime, timezone
        
        try:
            yield f"data: {json.dumps({'log': 'Bắt đầu tải dữ liệu lịch sử...', 'progress': 0})}\n\n"
            
            # Tải dữ liệu từ 2010-01-01 đến 2025-11-07
            start_date = datetime(2010, 1, 1, tzinfo=timezone.utc)
            end_date = datetime(2025, 11, 7, tzinfo=timezone.utc)
            
            yield f"data: {json.dumps({'log': f'Khoảng thời gian: {start_date.date()} -> {end_date.date()}', 'progress': 10})}\n\n"
            
            # Thực hiện tải dữ liệu
            load_historical_data_only(symbols=SYMBOLS, start_date=start_date, end_date=end_date)
            
            yield f"data: {json.dumps({'log': 'Hoàn thành tải dữ liệu!', 'progress': 100, 'status': 'completed'})}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'log': f'Lỗi: {str(e)}', 'status': 'error'})}\n\n"
    
    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response


def update_incremental_data_api(request):
    """API: Cập nhật dữ liệu incremental"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    try:
        from .fetch_data import run_incremental_update, SYMBOLS
        
        run_incremental_update(symbols=SYMBOLS)
        
        return JsonResponse({
            'status': 'success',
            'message': 'Đã cập nhật dữ liệu thành công'
        })
        
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)