"""
Script để tải đầy đủ dữ liệu lịch sử từ 2010 đến nay.
CẢNH BÁO: Script này sẽ XÓA toàn bộ dữ liệu cũ và tải lại từ đầu.
"""

import os
import sys
import django

# Setup Django
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'myproject.settings')
django.setup()

from core.fetch_data import run_full_data_pipeline, SYMBOLS

if __name__ == "__main__":
    print("="*80)
    print("CHƯƠNG TRÌNH TẢI ĐẦY ĐỦ DỮ LIỆU LỊCH SỬ")
    print("="*80)
    print("\nCẢNH BÁO: Script này sẽ:")
    print("  1. XÓA toàn bộ dữ liệu cũ trong InfluxDB")
    print("  2. Tải dữ liệu lịch sử từ 2010-01-01 đến 2025-09-14 (theo ngày)")
    print("  3. Tải dữ liệu gần đây từ 2025-09-15 đến nay (theo 5 phút)")
    print(f"\nSố symbol sẽ tải: {len(SYMBOLS)}")
    print(f"Danh sách: {', '.join(SYMBOLS)}")
    print("\nThời gian ước tính: 10-20 phút")
    print("="*80)
    
    confirm = input("\nBạn có chắc chắn muốn tiếp tục? (yes/no): ")
    
    if confirm.lower() == 'yes':
        print("\n🚀 Bắt đầu tải dữ liệu...")
        print("="*80)
        
        # Chạy pipeline đầy đủ
        run_full_data_pipeline(symbols=SYMBOLS)
        
        print("\n" + "="*80)
        print("✅ ĐÃ HOÀN THÀNH!")
        print("="*80)
        print("\nBạn có thể:")
        print("  1. Chạy server: python manage.py runserver")
        print("  2. Truy cập: http://127.0.0.1:8000/chart/AAPL/")
    else:
        print("\n❌ Đã hủy bỏ!")
