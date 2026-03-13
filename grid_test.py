"""
AI 좌표 테스트 스크립트
AI가 화면을 직접 분석하여 x_percent/y_percent 좌표를 반환하고 마우스를 이동합니다.
"""
import os
import time
import math
import json
import mss
import pydirectinput
from PIL import Image
from dotenv import load_dotenv
from google import genai
import ctypes

load_dotenv()

# DPI 스케일링 무시
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# Gemini 설정
try:
    client = genai.Client()
except Exception as e:
    print(f"Gemini 초기화 실패: {e}")
    client = None

def capture_screen():
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        screenshot = sct.grab(monitor)
        img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
        return img

def move_mouse_smoothly(end_x, end_y, duration=0.2):
    try:
        start_x, start_y = pydirectinput.position()
    except Exception:
        pydirectinput.moveTo(int(end_x), int(end_y))
        return

    dist = math.hypot(end_x - start_x, end_y - start_y)
    if dist < 5:
        pydirectinput.moveTo(int(end_x), int(end_y))
        return

    steps = max(int(duration * 60), 5)
    sleep_time = duration / steps

    for i in range(1, steps + 1):
        t = i / steps
        eased_t = (1 - math.cos(t * math.pi)) / 2
        current_x = start_x + (end_x - start_x) * eased_t
        current_y = start_y + (end_y - start_y) * eased_t
        pydirectinput.moveTo(int(current_x), int(current_y))
        time.sleep(sleep_time)

    pydirectinput.moveTo(int(end_x), int(end_y))

def percent_to_pixel(x_pct, y_pct):
    """비율 좌표(0.0~1.0)를 화면 픽셀 좌표로 변환"""
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        x = monitor["left"] + int(monitor["width"] * x_pct)
        y = monitor["top"] + int(monitor["height"] * y_pct)
        return x, y

def ai_find_target(screen_img, instruction):
    """AI에게 화면과 지시를 주고 클릭할 좌표를 받아옴"""
    if not client:
        print("  [ERROR] Gemini 클라이언트 없음")
        return None
    
    prompt = f"""너는 화면을 보고 클릭할 위치를 정확히 찾는 전문가야.
화면의 좌표는 비율(0.0~1.0)로 표현해. (0.0, 0.0)은 왼쪽 위, (1.0, 1.0)은 오른쪽 아래야.

유저 지시: "{instruction}"

반드시 아래 JSON만 반환해. 다른 텍스트 금지.
{{"action_type": "click", "x_percent": 가로비율, "y_percent": 세로비율, "reason": "이유"}}

클릭할 대상의 정확한 중심 좌표를 비율로 계산해서 알려줘."""

    try:
        response = client.models.generate_content(
            model='gemini-3.1-pro-preview',
            contents=[prompt, screen_img]
        )
        raw = response.text.replace('```json', '').replace('```', '').strip()
        result = json.loads(raw)
        return result
    except Exception as e:
        print(f"  [ERROR] AI 응답 오류: {e}")
        return None

def main():
    print("=== AI 좌표 테스트 (그리드 없음, 직접 좌표) ===")
    print("명령어:")
    print("  ai 지시 → AI가 화면 분석 후 마우스 이동 (예: ai 유튜브 클릭)")
    print("  0.5 0.3 → 수동으로 비율 좌표 입력하여 마우스 이동")
    print("  q       → 종료\n")
    
    while True:
        user_input = input(">>> ").strip()
        
        if not user_input:
            continue
        
        if user_input.lower() == 'q':
            print("종료합니다.")
            break
        
        # AI 모드
        if user_input.lower().startswith("ai "):
            instruction = user_input[3:].strip()
            if not instruction:
                print("  지시사항을 입력해주세요. (예: ai 유튜브 클릭)")
                continue
            
            print(f"  [AI] 화면 캡처 + 분석 중...")
            screen_img = capture_screen()
            screen_img.save("ai_test_screenshot.jpg")
            
            result = ai_find_target(screen_img, instruction)
            if result and "x_percent" in result:
                x_pct = result["x_percent"]
                y_pct = result["y_percent"]
                reason = result.get("reason", "")
                print(f"  [AI 판단] 좌표: ({x_pct:.3f}, {y_pct:.3f}) | 이유: {reason}")
                
                x, y = percent_to_pixel(x_pct, y_pct)
                print(f"  => 픽셀 좌표: ({x}, {y})")
                print(f"  마우스 이동 중...")
                move_mouse_smoothly(x, y, duration=0.2)
                print(f"  완료! (클릭은 하지 않음)")
                
                confirm = input("  맞으면 Enter, 클릭하려면 'c': ").strip()
                if confirm.lower() == 'c':
                    pydirectinput.click()
                    print("  클릭!")
            else:
                print("  [ERROR] AI가 유효한 응답을 반환하지 못함")
            print()
            continue
        
        # 수동 비율 입력 모드
        parts = user_input.split()
        if len(parts) == 2:
            try:
                x_pct = float(parts[0])
                y_pct = float(parts[1])
                if 0 <= x_pct <= 1 and 0 <= y_pct <= 1:
                    x, y = percent_to_pixel(x_pct, y_pct)
                    print(f"  ({x_pct:.2f}, {y_pct:.2f}) => 픽셀({x}, {y})")
                    move_mouse_smoothly(x, y, duration=0.2)
                    print(f"  완료!\n")
                else:
                    print("  0.0~1.0 범위로 입력해주세요.")
            except ValueError:
                print("  숫자 두 개를 입력해주세요. (예: 0.5 0.3)")
        else:
            print("  'ai 지시' 또는 '0.5 0.3' 형식으로 입력해주세요.")

if __name__ == "__main__":
    main()
