# 📊 Stock Market Analysis & Prediction Platform

## 🎯 Tổng quan Dự án

**Đồ án môn BigData** - Hệ thống phân tích và dự đoán chứng khoán sử dụng Django, InfluxDB và Machine Learning.

Dự án thu thập, lưu trữ và phân tích dữ liệu thời gian thực (time-series) của 20 cổ phiếu hàng đầu từ thị trường Mỹ, kết hợp các chỉ báo kỹ thuật (Technical Analysis) và Machine Learning để dự đoán xu hướng giá.

---

## 🏗️ Kiến trúc Hệ thống

```
┌─────────────────┐
│   yfinance API  │ ──► Lấy dữ liệu realtime (5 min interval)
└─────────────────┘
         │
         ▼
┌─────────────────┐
│  Django Backend │ ──► Xử lý logic, ML models, Technical Analysis
└─────────────────┘
         │
         ▼
┌─────────────────┐
│   InfluxDB      │ ──► Time-series database (20 stocks x ~2000 records)
└─────────────────┘
         │
         ▼
┌─────────────────┐
│  Web Interface  │ ──► Dashboard, Charts, ML Predictions
└─────────────────┘
```

**Tech Stack:**
- **Backend**: Django 5.0.10 (Python 3.10)
- **Database**: InfluxDB v2.7.12 (Time-series)
- **ML Libraries**: scikit-learn, pandas-ta, numpy
- **Data Source**: yfinance (Yahoo Finance API)
- **Frontend**: Bootstrap 5, Chart.js, Luxon

---

## ✨ Tính năng Chính

### 1️⃣ **Dashboard Tổng quan** (`/dashboard/`)
![Dashboard](docs/dashboard.png)

**Chức năng:**
- ✅ **Top 5 Gainers/Losers** - Cổ phiếu tăng/giảm mạnh nhất
- ✅ **Market Summary** - 4 chỉ số: Total stocks, Gainers, Losers, Avg change
- ✅ **Heat Map** - Bản đồ nhiệt với màu sắc theo % thay đổi (click vào để xem chi tiết)
- ✅ **All Stocks Table** - Bảng tổng hợp với giá hiện tại, thay đổi, nút "View Chart"
- ✅ **Total Volume 24h** - Tổng khối lượng giao dịch

**Code highlights:**
```python
# core/views.py - dashboard_view()
- Query InfluxDB lấy giá đóng cửa 2 ngày gần nhất
- Tính toán change_percent cho mỗi symbol
- Sắp xếp để lấy Top Gainers/Losers
- Tính toán màu sắc cho heatmap (opacity dựa trên abs_change)
```

**Công nghệ sử dụng:**
- InfluxDB Flux query với `pivot()` để gộp fields
- Gradient CSS cho UI cards
- Bootstrap grid system

---

### 2️⃣ **Technical Indicators** (`/chart/<symbol>/`)
![Technical Indicators](docs/technical.png)

**Các chỉ báo được tích hợp:**

#### 📈 **RSI (Relative Strength Index)**
- **Thang đo**: 0-100
- **Overbought**: > 70 (màu đỏ)
- **Oversold**: < 30 (màu xanh)
- **Ý nghĩa**: Đo sức mạnh tương đối của giá

#### 📊 **MACD (Moving Average Convergence Divergence)**
- **Components**: MACD line, Signal line, Histogram
- **Tín hiệu mua**: MACD cắt lên Signal (histogram > 0)
- **Tín hiệu bán**: MACD cắt xuống Signal (histogram < 0)
- **Ý nghĩa**: Đo momentum và xu hướng

#### 🎯 **Bollinger Bands**
- **3 đường**: Upper, Middle (SMA 20), Lower
- **Standard deviation**: ±2σ
- **Ý nghĩa**: 
  - Giá chạm Upper → Có thể điều chỉnh giảm
  - Giá chạm Lower → Có thể phục hồi
  - Dải thu hẹp → Chuẩn bị breakout

**Code highlights:**
```python
# core/views.py - chart_view()
import pandas_ta as ta

# Tính RSI
df['rsi'] = ta.rsi(df['close'], length=14)

# Tính MACD
macd = ta.macd(df['close'], fast=12, slow=26, signal=9)

# Tính Bollinger Bands
bbands = ta.bbands(df['close'], length=20, std=2)
```

**Hiển thị:**
- **Biểu đồ 1**: Giá + Volume + EMA + Bollinger Bands (overlay)
- **Biểu đồ 2**: RSI với vạch cảnh báo 30/70
- **Biểu đồ 3**: MACD với histogram màu động

---

### 3️⃣ **Machine Learning Prediction** (`/ml/<symbol>/`)
![ML Prediction](docs/ml.png)

**So sánh 2 Models:**

| Model | Description | Parameters |
|-------|-------------|------------|
| **Linear Regression** | Baseline model | Default sklearn |
| **Random Forest** | Ensemble model | n_estimators=100, max_depth=10 |

**Features (10 total):**
1. `open`, `high`, `low`, `close`, `volume` - Dữ liệu giá
2. `rsi` - Relative Strength Index
3. `macd` - MACD indicator
4. `ma_7` - Moving Average 7 ngày
5. `ma_30` - Moving Average 30 ngày
6. `price_change` - % thay đổi giá

**Metrics đánh giá:**
- **MAE** (Mean Absolute Error) - Sai số trung bình tuyệt đối
- **RMSE** (Root Mean Squared Error) - Căn bậc hai sai số bình phương
- **R² Score** - Hệ số xác định (0-1, càng cao càng tốt)

**Backtesting Engine:**
```python
# Chiến lược: "Mua khi dự đoán tăng > 1%, giữ 1 ngày"
test_df['signal'] = test_df['predicted_change'] > 1
test_df['actual_return'] = test_df['target'] / test_df['close'] - 1

# Tính P&L
win_rate = winning_trades / total_trades * 100
total_return = (trades['actual_return'] + 1).prod() - 1
```

**Kết quả mong đợi:**
- Random Forest thường **tốt hơn 20-40%** so với Linear Regression
- Win rate: ~55-65%
- Features quan trọng nhất: `close`, `rsi`, `volume`

**Code highlights:**
```python
# core/views.py - ml_prediction_view()
- Training: 80% data, Testing: 20% data
- Feature importance từ Random Forest
- Backtesting với chiến lược đơn giản
- So sánh mae_improvement, rmse_improvement
```

---

### 4️⃣ **Data Quality Dashboard** (`/data-quality/`)
![Data Quality](docs/quality.png)

**Chức năng giám sát:**

#### 📊 **Summary Statistics**
- Total Symbols: 20
- Total Records: ~40,000 (7 days)
- Avg Completeness: %
- Data Gaps Detected: số lượng

#### 🔍 **Quality Metrics (per symbol)**
1. **Completeness** - % records so với expected (7 days x 24h x 12 records/hour)
2. **Missing Gaps** - Số lần gap > 2 hours giữa các records
3. **Outliers** - Số lần giá thay đổi > 20% trong 1 record
4. **Quality Score** - Điểm tổng hợp (0-100)

#### 🎯 **Quality Score Formula**
```python
quality_score = 100 - (missing_gaps * 2) - (outliers * 5)
```

**Status Badges:**
- 🟢 **Excellent** - Score ≥ 90
- 🔵 **Good** - Score ≥ 70
- 🟡 **Fair** - Score ≥ 50
- 🔴 **Poor** - Score < 50

#### 📈 **Price Range Statistics**
- Min/Max/Avg Price (7 days)
- Volatility: High/Medium/Low
- Range calculation

**Code highlights:**
```python
# core/views.py - data_quality_view()
- Kiểm tra missing data (gap > 2 hours)
- Phát hiện outliers (change > 20%)
- Tính completeness vs expected records
- Quality score tổng hợp
```

---

## 📂 Cấu trúc Thư mục

```
myproject/
├── core/                           # Django app chính
│   ├── views.py                   # 900+ dòng: Dashboard, ML, Charts, Quality
│   ├── urls.py                    # URL routing
│   ├── models.py                  # Django models (trống)
│   ├── influxdb_client.py         # InfluxDB connection wrapper
│   ├── fetch_data.py              # yfinance data fetching
│   └── templaces/                 # Templates (lỗi chính tả "templates")
│       ├── base.html              # Base template với Bootstrap
│       ├── home.html              # Trang chủ - chọn symbol
│       ├── dashboard.html         # Dashboard tổng quan
│       ├── chart.html             # Biểu đồ với technical indicators
│       ├── ml_predict.html        # ML prediction results
│       └── data_quality.html      # Data quality dashboard
├── myproject/                     # Django project settings
│   ├── settings.py               # INFLUXDB_CONFIG
│   ├── urls.py                   # Root URL config
│   └── wsgi.py
├── manage.py                      # Django CLI
├── db.sqlite3                     # Django SQLite (auth, sessions)
└── README.md                      # Documentation (file này)
```

---

## 🚀 Hướng dẫn Cài đặt

### 1. **Clone Repository**
```bash
git clone <repository-url>
cd myproject
```

### 2. **Cài đặt Python Dependencies**
```bash
pip install django==5.0.10
pip install influxdb-client
pip install yfinance
pip install pandas
pip install scikit-learn
pip install pandas-ta
pip install numpy
```

Hoặc từ file requirements.txt (nếu có):
```bash
pip install -r requirements.txt
```

### 3. **Cài đặt và Cấu hình InfluxDB**

#### **Option A: Docker (Recommended)**
```bash
docker run -d -p 8086:8086 \
  -v influxdb-data:/var/lib/influxdb2 \
  influxdb:2.7
```

#### **Option B: Windows Installer**
1. Download InfluxDB v2.7: https://portal.influxdata.com/downloads/
2. Chạy installer
3. Setup qua UI: http://localhost:8086

#### **Setup Initial Configuration**
```bash
# Truy cập UI
http://localhost:8086

# Tạo organization: my_org
# Tạo bucket: doan
# Tạo API token → Copy token
```

### 4. **Cấu hình Django Settings**
Sửa file `myproject/settings.py`:

```python
INFLUXDB_CONFIG = {
    "url": "http://localhost:8086",
    "token": "YOUR_TOKEN_HERE",  # ← Paste token từ InfluxDB UI
    "org": "my_org",
    "bucket": "doan",
}
```

### 5. **Migrate Database (Django)**
```bash
python manage.py migrate
```

### 6. **Lấy dữ liệu Stocks lần đầu**
```bash
# Option 1: Qua Web UI
python manage.py runserver
# Truy cập: http://127.0.0.1:8000/update-stocks/

# Option 2: Python shell
python manage.py shell
>>> from core.fetch_data import run_full_data_pipeline
>>> run_full_data_pipeline()
```

**Lưu ý:** Lần đầu fetch ~40,000 records, mất khoảng **10-15 phút**.

### 7. **Chạy Development Server**
```bash
python manage.py runserver
```

Truy cập: http://127.0.0.1:8000/

---

## 📊 Danh sách 20 Stocks

```python
SYMBOLS = [
    "AAPL",   # Apple
    "GOOG",   # Google
    "AMZN",   # Amazon
    "MSFT",   # Microsoft
    "META",   # Meta (Facebook)
    "TSLA",   # Tesla
    "NFLX",   # Netflix
    "NVDA",   # NVIDIA
    "INTC",   # Intel
    "AMD",    # AMD
    "JPM",    # JPMorgan
    "V",      # Visa
    "JNJ",    # Johnson & Johnson
    "WMT",    # Walmart
    "PG",     # Procter & Gamble
    "UNH",    # UnitedHealth
    "MA",     # Mastercard
    "HD",     # Home Depot
    "DIS",    # Disney
    "PYPL"    # PayPal
]
```

---

## 🎨 Screenshots

### 1. Trang chủ - Stock Selection
![Home](docs/home.png)
- Grid 5 cột hiển thị 20 symbols
- Mỗi symbol có nút "ML" để xem dự đoán
- 3 nút chính: Dashboard, Compare All, Data Quality

### 2. Dashboard Tổng quan
![Dashboard](docs/dashboard.png)
- Top Gainers/Losers cards
- Heat Map với color gradient
- Market Summary với 4 metrics
- All Stocks Table với filter

### 3. Technical Analysis Chart
![Chart](docs/chart.png)
- Candlestick chart với volume
- RSI indicator (biểu đồ riêng)
- MACD histogram
- Bollinger Bands overlay
- EMA(12) và EMA(26)

### 4. ML Prediction
![ML](docs/ml.png)
- Model comparison table
- Feature importance bar chart
- Backtesting results với P&L
- Winner badge cho model tốt hơn

### 5. Data Quality
![Quality](docs/quality.png)
- Quality score per symbol
- Completeness progress bars
- Missing gaps detection
- Outliers count
- Price range statistics

---

## 🔧 API Endpoints

| URL | Method | Description |
|-----|--------|-------------|
| `/` | GET | Trang index/landing |
| `/select/` | GET | Trang chọn stock |
| `/dashboard/` | GET | Dashboard tổng quan |
| `/chart/<symbol>/` | GET | Biểu đồ chi tiết 3 ngày |
| `/chart/<symbol>/7d/` | GET | Biểu đồ 7 ngày |
| `/chart/<symbol>/30d/` | GET | Biểu đồ 30 ngày |
| `/ml/<symbol>/` | GET | ML prediction page |
| `/ml-predict/<symbol>/` | GET | API trả về JSON prediction |
| `/data-quality/` | GET | Data quality dashboard |
| `/update-stocks/` | GET | Update dữ liệu incremental |
| `/compare-all/` | GET | So sánh tất cả stocks |
| `/api/total-records/` | GET | API đếm tổng records |

---

## 📈 Database Schema (InfluxDB)

### Measurement Structure
```
Measurement: <SYMBOL> (e.g., "AAPL", "GOOG")
Fields:
  - open: float
  - high: float
  - low: float
  - close: float
  - volume: float (cố ý dùng float để tránh conflict)
Tags: (none)
Timestamp: RFC3339 (ISO 8601)
```

### Query Example
```flux
from(bucket: "doan")
  |> range(start: -7d)
  |> filter(fn: (r) => r._measurement == "AAPL")
  |> filter(fn: (r) => r._field == "close")
  |> sort(columns: ["_time"])
```

---

## 🧪 Testing

### 1. Test InfluxDB Connection
```bash
# Truy cập: http://127.0.0.1:8000/test-influx/
# Kết quả: {"status": "success", ...}
```

### 2. Test Data Fetching
```python
python manage.py shell
>>> from core.fetch_data import SYMBOLS
>>> from core.influxdb_client import InfluxDBConnection
>>> influx = InfluxDBConnection()
>>> query_api = influx.get_client().query_api()
>>> # Test query
```

### 3. Test ML Model
```bash
# Truy cập: http://127.0.0.1:8000/ml/AAPL/
# Kiểm tra:
# - MAE < 10
# - R² > 0.5
# - Win rate > 50%
```

---

## 🐛 Troubleshooting

### ❌ **Lỗi: "organization name 'my-org' not found"**
**Nguyên nhân:** Tên organization trong settings.py không khớp với InfluxDB.

**Giải pháp:**
1. Kiểm tra org name trong InfluxDB UI
2. Sửa `INFLUXDB_CONFIG['org']` trong `settings.py`
3. Restart Django server

### ❌ **Lỗi: "field type conflict: volume is type integer, already exists as type float"**
**Nguyên nhân:** InfluxDB yêu cầu type consistency.

**Giải pháp:**
```python
# fetch_data.py - dòng 48
volume = float(row["Volume"]...)  # ← Đã fix
```

Hoặc xóa bucket và tạo lại:
```bash
influx bucket delete -n doan
influx bucket create -n doan -o my_org
```

### ❌ **Lỗi: "Invalid filter: multiply"**
**Nguyên nhân:** Django template không có filter `multiply`.

**Giải pháp:** Đã fix bằng cách tính toán trong Python view thay vì template.

### ❌ **Dashboard không hiển thị dữ liệu**
**Nguyên nhân:** Chưa fetch dữ liệu hoặc bucket trống.

**Giải pháp:**
```bash
# Truy cập: http://127.0.0.1:8000/update-stocks/
# Hoặc chạy: run_full_data_pipeline()
```

---

## 📚 Kiến thức Sử dụng

### **1. Big Data Concepts**
- **Time-series Database**: InfluxDB tối ưu cho dữ liệu time-series
- **Incremental Updates**: Chỉ lấy dữ liệu mới (từ timestamp cuối)
- **Data Pipeline**: Fetch → Process → Store → Analyze

### **2. Technical Analysis**
- **RSI**: Momentum oscillator (14 periods)
- **MACD**: Trend-following indicator (12/26/9)
- **Bollinger Bands**: Volatility indicator (20 periods, 2σ)
- **EMA**: Exponential Moving Average (12/26)

### **3. Machine Learning**
- **Feature Engineering**: Tạo features từ raw data
- **Model Comparison**: Linear vs Tree-based
- **Backtesting**: Test strategy trên historical data
- **Metrics**: MAE, RMSE, R², Win Rate

### **4. Data Quality**
- **Completeness**: % records vs expected
- **Consistency**: Phát hiện outliers
- **Timeliness**: Kiểm tra latest update
- **Accuracy**: Missing data gaps

---

## 🎓 Điểm Nổi bật cho Đồ án

### ✅ **Tính Đầy đủ**
1. ✅ Big Data pipeline hoàn chỉnh (Fetch → Store → Analyze)
2. ✅ Time-series database (InfluxDB)
3. ✅ 20 stocks với ~40,000 records
4. ✅ Real-time updates (incremental)

### ✅ **Tính Phân tích**
1. ✅ 3 Technical Indicators (RSI, MACD, Bollinger)
2. ✅ 2 ML Models với so sánh
3. ✅ Backtesting engine
4. ✅ Feature importance analysis

### ✅ **Tính Trực quan**
1. ✅ Dashboard với 4 views khác nhau
2. ✅ Interactive charts (Chart.js)
3. ✅ Color-coded heatmap
4. ✅ Responsive design

### ✅ **Tính Giám sát**
1. ✅ Data quality metrics
2. ✅ Completeness tracking
3. ✅ Outlier detection
4. ✅ Missing data alerts

---

## 📝 Roadmap (Nâng cấp tương lai)

### **Phase 2 (Optional)**
- [ ] Alert System (Email/Telegram khi RSI > 70)
- [ ] Portfolio Management (Paper trading)
- [ ] Sentiment Analysis (Twitter/News)
- [ ] WebSocket real-time updates
- [ ] LSTM model cho time-series
- [ ] Multi-user authentication

### **Phase 3 (Advanced)**
- [ ] Deploy to Cloud (AWS/Azure)
- [ ] Docker Compose cho production
- [ ] CI/CD pipeline
- [ ] Kubernetes orchestration
- [ ] API Gateway với rate limiting

---

## 👥 Credits

**Developed by:** [Your Name]
**Course:** Big Data
**Semester:** HK1 2025-2026
**Institution:** [Your University]

**Libraries Used:**
- Django 5.0.10
- InfluxDB Client
- yfinance
- scikit-learn
- pandas-ta
- Chart.js
- Bootstrap 5

---

## 📄 License

This project is for educational purposes only.

---

## 📞 Contact & Support

- **Email:** [your-email@example.com]
- **GitHub:** [your-github]
- **Demo:** [demo-link]

---

## 🎉 Kết luận

Dự án này minh họa khả năng:
1. ✅ Xây dựng Big Data pipeline với Django + InfluxDB
2. ✅ Áp dụng Technical Analysis vào thực tế
3. ✅ So sánh ML models và backtesting
4. ✅ Giám sát Data Quality
5. ✅ Tạo UI/UX trực quan và responsive

**Phù hợp cho:** Đồ án môn BigData, Machine Learning, hoặc Data Analysis.

**Thời gian hoàn thành:** 1 ngày (8-10 giờ)

---

**Last Updated:** December 9, 2025
**Version:** 1.0.0
