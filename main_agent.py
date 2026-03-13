import os
import time
import json
import mss
import math
import random
import pydirectinput
from PIL import Image, ImageChops, ImageStat
from dotenv import load_dotenv
from google import genai
# from vision_utils import draw_grid_on_image  # 그리드 시스템 제거됨
import ctypes
from datetime import datetime
import threading
import io

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QTextEdit, QInputDialog, QMessageBox
)
from PySide6.QtCore import Qt, QThread, Signal, QObject

# Windows 디스플레이 배율(스케일링) 무시 설정 (클릭 좌표 오차 방지)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# 게임 프로필 로드 함수
def load_game_profiles():
    profile_path = "game_profiles.json"
    if os.path.exists(profile_path):
        with open(profile_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"디폴트": {"instruction": "추가 지시사항 없음", "saved_command": ""}}

def save_game_profiles(profiles):
    with open("game_profiles.json", "w", encoding="utf-8") as f:
        json.dump(profiles, f, ensure_ascii=False, indent=4)

# 그리드 시스템 제거됨 - AI가 직접 좌표를 반환

# 전역 변수로 현재 게임 세팅 유지
current_game_profile_name = "디폴트"
current_game_profile_instruction = ""
is_first_turn = True

# 환경 변수 로드
load_dotenv()

# Gemini 설정
try:
    client = genai.Client()
except Exception as e:
    print(f"Gemini Client 초기화 에러: {e}")
    client = None

# SYSTEM_INSTRUCTION
SYSTEM_INSTRUCTION = """
너는 화면을 보고 조작하는 게임 플레이 에이전트야.
현재 화면을 파악하고 다음에 무슨 행동을 할지 아래 JSON 형식으로 반환해. 다른 텍스트는 금지야.

[중요 룰]
- 화면 해상도는 3240x2160 픽셀이야.
- 화면의 좌표는 비율(0.00 ~ 1.00)로 표현해. (0.00, 0.00)은 왼쪽 위, (1.00, 1.00)은 오른쪽 아래야.
- 클릭할 위치를 지정할 때는 해당 요소의 중심 좌표를 비율로 정확히 계산해서 알려줘.
- 예시: 화면 정 중앙을 클릭하려면 x_percent=0.5, y_percent=0.5
- 예시: 왼쪽 위 모서리 근처 = x_percent=0.05, y_percent=0.05
- 예시: 오른쪽 아래 모서리 근처 = x_percent=0.95, y_percent=0.95

[JSON 형식]
{
    "action_type": "click" | "double_click" | "keyboard" | "wait" | "done",
    "target": "누를 키보드 버튼 이름 (예: space, a, enter)",
    "x_percent": 클릭할 위치의 가로 비율 (0.00~1.00, 클릭이 아니면 0),
    "y_percent": 클릭할 위치의 세로 비율 (0.00~1.00, 클릭이 아니면 0),
    "reason": "왜 이 행동을 결정했는지 짧게 설명"
}
- "click": 한 번 클릭 (버튼, 링크, 아이콘 등)
- "double_click": 더블클릭 (바탕화면 아이콘, 파일 열기 등)
- "wait": 화면이 로딩 중이거나 아직 준비되지 않았을 때 잠시 기다리는 용도
- "done": 목표를 완전히 달성해서 더 이상 할 일이 없을 때 사용

[사용자 지시사항]
이 부분은 사용자가 실시간으로 입력한 지시사항입니다. 이 지시사항을 최우선으로 따라야 합니다.
유저 지시: {user_instruction}
"""

def capture_screen():
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        screenshot = sct.grab(monitor)
        img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
        return img

def describe_scene(image):
    if not client:
        return "Api Key 오류로 분석 불가"
        
    prompt = "현재 화면에 어떤 것들이 보이는지 짧게 2~3줄로 설명해줘. 어떤 버튼이나 인터페이스가 있는지 위주로."
    try:
        response = client.models.generate_content(
            model='gemini-3.1-flash-image-preview',
            contents=[prompt, image]
        )
        return response.text.strip()
    except Exception as e:
        return f"상황 파악 실패: {e}"

def load_past_examples(category_name, limit=5):
    """Few-shot context로 사용할 이미지+텍스트 족 로드"""
    examples = []
    base_dir = os.path.join("learned_data", category_name)
    if not os.path.exists(base_dir):
        return examples
        
    json_files = sorted([f for f in os.listdir(base_dir) if f.endswith(".json")])
    recent_json_files = json_files[-limit:]
    
    for json_file in recent_json_files:
        timestamp = json_file.replace(".json", "")
        img_path = os.path.join(base_dir, f"{timestamp}.jpg")
        json_path = os.path.join(base_dir, json_file)
        
        if os.path.exists(img_path):
            try:
                img = Image.open(img_path)
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                user_instruction = data.get("instruction", "")
                context_str = f"과거 예시 지시: {user_instruction}"
                examples.extend([context_str, img])
            except Exception as e:
                print(f"과거 예시 로드 실패: {e}")
                
    return examples

def load_learned_instructions(category_name):
    """학습된 지시사항 목록을 시간순으로 로드"""
    instructions = []
    base_dir = os.path.join("learned_data", category_name)
    if not os.path.exists(base_dir):
        return instructions
        
    json_files = sorted([f for f in os.listdir(base_dir) if f.endswith(".json")])
    
    for json_file in json_files:
        json_path = os.path.join(base_dir, json_file)
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            instructions.append(data.get("instruction", ""))
        except Exception as e:
            print(f"지시사항 로드 실패: {e}")
    
    return instructions

def think_and_decide(image, user_instruction, category_name=""):
    if not client:
        return {"action_type": "wait", "reason": "Api Key 오류로 대기 중"}
        
    dynamic_instruction = SYSTEM_INSTRUCTION.replace("{user_instruction}", user_instruction)
    if current_game_profile_instruction:
        dynamic_instruction += f"\n\n[현재 게임({current_game_profile_name}) 특수 지시사항]\n{current_game_profile_instruction}"
        
    prompt = "유저의 지시사항을 무조건 따르고, 가이드라인에 맞춰 행동을 결정해서 JSON으로 응답해줘."
    
    contents = [dynamic_instruction]
    
    # 실행모드일 경우 과거 학습 데이터(Few-Shot) 추가
    if category_name:
        past_examples = load_past_examples(category_name)
        if past_examples:
            contents.append("[과거 학습 데이터 예시 (참고용. 이 예시들을 보고 유저가 원하는 행동의 패턴을 파악해!)]")
            contents.extend(past_examples)
            contents.append("[현재 상황 및 지시사항 시작]")
            
    contents.extend([prompt, image])
    
    try:
        response = client.models.generate_content(
            model='gemini-3.1-pro-preview',
            contents=contents
        )
        
        raw_text = response.text.replace('```json', '').replace('```', '').strip()
        decision = json.loads(raw_text)
        return decision
        
    except json.JSONDecodeError:
        return {"action_type": "wait", "reason": "응답 파싱 실패 (이상한 텍스트 반환)"}
    except Exception as e:
        return {"action_type": "wait", "reason": f"API 통신 오류: {e}"}

def move_mouse_smoothly(end_x, end_y, duration=0.1):
    """
    현재 마우스 위치에서 목표 좌표까지 부드럽게 글라이딩하듯 이동합니다.
    """
    try:
        start_x, start_y = pydirectinput.position()
    except Exception:
        pydirectinput.moveTo(int(end_x), int(end_y))
        return

    # 목표 좌표와 너무 가까우면 그냥 바로 이동
    dist = math.hypot(end_x - start_x, end_y - start_y)
    if dist < 5:
        pydirectinput.moveTo(int(end_x), int(end_y))
        return

    # 스텝 수: 짧은 시간에 빠르게 (초당 약 60프레임)
    steps = max(int(duration * 60), 5)
    sleep_time = duration / steps

    for i in range(1, steps + 1):
        t = i / steps
        # 부드러운 가감속 (Cosine interpolation)
        eased_t = (1 - math.cos(t * math.pi)) / 2
        
        current_x = start_x + (end_x - start_x) * eased_t
        current_y = start_y + (end_y - start_y) * eased_t
        
        pydirectinput.moveTo(int(current_x), int(current_y))
        time.sleep(sleep_time)

    # 최종 보정: 정확한 목표 좌표로 이동
    pydirectinput.moveTo(int(end_x), int(end_y))

def execute_action(decision, log_signal=None):
    action = decision.get("action_type", "wait")
    reason = decision.get("reason", "이유 없음")
    
    msg = f"\n[AI 결정] 행동: {action.upper()} | 이유: {reason}"
    if log_signal: log_signal.emit(msg)
    
    try:
        if action == "keyboard":
            key = decision.get("target", "")
            if key:
                if log_signal: log_signal.emit(f"   ㄴ 키보드 입력: '{key}'")
                pydirectinput.keyDown(key)
                time.sleep(0.1)
                pydirectinput.keyUp(key)
            else:
                if log_signal: log_signal.emit("   ㄴ [WARNING] 키보드 타겟이 지정되지 않음.")
                
        elif action == "click":
            x_pct = decision.get("x_percent", 0)
            y_pct = decision.get("y_percent", 0)
            if x_pct > 0 or y_pct > 0:
                with mss.mss() as sct:
                    monitor = sct.monitors[1]
                    width, height = monitor["width"], monitor["height"]
                    x = monitor["left"] + int(width * x_pct)
                    y = monitor["top"] + int(height * y_pct)
                    
                    if log_signal: log_signal.emit(f"   ㄴ 마우스 클릭: ({x_pct:.2f}, {y_pct:.2f}) => 픽셀({x}, {y})")
                    
                    move_mouse_smoothly(x, y, duration=0.1)
                    time.sleep(0.1)
                    pydirectinput.click()
            else:
                if log_signal: log_signal.emit("   ㄴ [WARNING] 클릭 좌표가 지정되지 않음.")
                
        elif action == "double_click":
            x_pct = decision.get("x_percent", 0)
            y_pct = decision.get("y_percent", 0)
            if x_pct > 0 or y_pct > 0:
                with mss.mss() as sct:
                    monitor = sct.monitors[1]
                    width, height = monitor["width"], monitor["height"]
                    x = monitor["left"] + int(width * x_pct)
                    y = monitor["top"] + int(height * y_pct)
                    
                    if log_signal: log_signal.emit(f"   ㄴ 더블클릭: ({x_pct:.2f}, {y_pct:.2f}) => 픽셀({x}, {y})")
                    
                    move_mouse_smoothly(x, y, duration=0.1)
                    time.sleep(0.1)
                    pydirectinput.click()
                    time.sleep(0.08)
                    pydirectinput.click()
            else:
                if log_signal: log_signal.emit("   ㄴ [WARNING] 더블클릭 좌표가 지정되지 않음.")
                
        elif action == "wait":
            if log_signal: log_signal.emit("   ㄴ 대기합니다.")
            
    except Exception as e:
        if log_signal: log_signal.emit(f"   ㄴ [ERROR] 행동 실행 에러: {e}")

# ================= BACKGROUND WORKERS =================

class MonitoringWorker(QThread):
    log_signal = Signal(str)
    scene_changed_signal = Signal(object, str) # image, description
    
    def __init__(self, agent_gui):
        super().__init__()
        self.agent_gui = agent_gui
        self.is_running = True
        
    def run(self):
        while self.is_running:
            if self.agent_gui.state == "MONITORING" and self.agent_gui.reference_image:
                try:
                    current_image = capture_screen()
                    diff = ImageChops.difference(self.agent_gui.reference_image, current_image)
                    stat = ImageStat.Stat(diff)
                    total_diff = sum(stat.sum)
                    max_diff = 255.0 * 3 * diff.width * diff.height
                    diff_ratio = total_diff / max_diff if max_diff > 0 else 0
                    
                    if diff_ratio > 0.08:
                        self.log_signal.emit(f"\n[감지] 화면 변화 감지! (변화율: {diff_ratio*100:.1f}%)")
                        self.log_signal.emit("상황 파악 중...")
                        # UI 쓰레드를 건드리지 않기 위해 상태 변경을 외부(메인 큐)에 요청하거나 간접 조작
                        self.agent_gui.state = "WAITING"
                        
                        current_image.save("ai_vision_debug.jpg")
                        scene = describe_scene(current_image)
                        
                        self.scene_changed_signal.emit(current_image, scene)
                        
                except Exception as e:
                    self.log_signal.emit(f"모니터링 중 에러: {e}")
            
            time.sleep(3)
            
    def stop(self):
        self.is_running = False

class ActionWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal()
    
    def __init__(self, user_input, mode, category):
        super().__init__()
        self.user_input = user_input
        self.mode = mode
        self.category = category
        
    def run(self):
        if self.mode == "학습모드":
            self.learning_sequence()
        else:
            self.execution_sequence()
        self.finished_signal.emit()

    def learning_sequence(self):
        self.log_signal.emit(f"\n[학습 모드] '{self.category}' 프로필로 현재 화면과 지시사항을 저장합니다...")
        
        original_img = capture_screen()
        
        base_dir = os.path.join("learned_data", self.category)
        os.makedirs(base_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        img_path = os.path.join(base_dir, f"{timestamp}.jpg")
        json_path = os.path.join(base_dir, f"{timestamp}.json")
        
        original_img.save(img_path)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump({"instruction": self.user_input, "timestamp": timestamp}, f, ensure_ascii=False, indent=4)
            
        self.log_signal.emit(f"== 학습 완료: {timestamp}.jpg 및 .json 저장됨 ==")
        
    def execution_sequence(self):
        # 학습된 데이터 확인
        past_examples = load_past_examples(self.category)
        instructions = load_learned_instructions(self.category)
        
        if not instructions:
            self.log_signal.emit(f"\n[실행 모드] '{self.category}' 프로필에 학습된 데이터가 없습니다!")
            self.log_signal.emit("먼저 '학습모드'로 전환하여 명령을 학습시켜 주세요.")
            return
        
        # 학습된 지시사항들을 하나의 참고 문맥으로 요약
        example_summary = "\n".join([f"  - {inst}" for inst in instructions])
        self.log_signal.emit(f"\n[실행 모드] '{self.category}' 프로필의 학습 데이터를 참고하여 자율 실행합니다.")
        self.log_signal.emit(f"참고 지시사항 {len(instructions)}개:\n{example_summary}")
        self.log_signal.emit("AI가 현재 화면을 보고 독립적으로 판단합니다...\n")
        
        # 자율 실행 루프: 연속 wait 3회 시 종료
        max_turns = 30  # 안전장치: 무한 루프 방지
        consecutive_waits = 0
        max_consecutive_waits = 3  # 연속 wait 이 횟수만큼 나오면 종료
        
        for turn in range(1, max_turns + 1):
            self.log_signal.emit(f"\n--- [턴 {turn}] 현재 화면을 캡처하여 판단 중... ---")
            
            # 현재 화면 실시간 캡처
            current_img = capture_screen()
            current_img.save("ai_vision_debug.jpg")
            
            # AI에게 보낼 지시: 학습 데이터는 참고만, 현재 화면 기반으로 독립 판단
            auto_instruction = (
                f"아래는 과거 유저가 학습시킨 예시 지시사항들이야 (참고만 해):\n{example_summary}\n\n"
                f"위 예시들을 참고해서 현재 화면 상태를 보고 네가 스스로 다음에 할 행동을 판단해. "
                f"예시를 그대로 따르지 말고, 현재 화면에 맞는 최선의 행동을 결정해. "
                f"만약 화면이 로딩 중이거나 아직 준비되지 않았다면 action_type을 'wait'으로 해서 기다려. "
                f"목표를 완전히 달성해서 정말 더 이상 할 일이 없을 때만 action_type을 'done'으로 해."
            )
            
            self.log_signal.emit(f"Brain: 현재 화면 기반으로 독립 판단 중... ({time.strftime('%H:%M:%S')})")
            decision = think_and_decide(current_img, auto_instruction, self.category)
            
            act_type = decision.get("action_type", "wait")
            reason = decision.get("reason", "")
            self.log_signal.emit(f"결정: [{act_type}] 사유: {reason}")
            
            # 'done'이면 완전 종료
            if act_type == "done":
                self.log_signal.emit("\n== AI가 목표를 달성했다고 판단. 자율 실행 종료. ==")
                break
            
            # 'wait'이면 대기 후 재시도 (연속 횟수 체크)
            if act_type == "wait":
                consecutive_waits += 1
                self.log_signal.emit(f"   ㄴ 대기 중... (연속 {consecutive_waits}/{max_consecutive_waits}회)")
                if consecutive_waits >= max_consecutive_waits:
                    self.log_signal.emit(f"\n== 연속 {max_consecutive_waits}회 대기 판단. 자율 실행 종료. ==")
                    break
                time.sleep(3)  # 로딩 등 대기 시 3초 후 재시도
                continue
            
            # 행동을 수행했으면 연속 wait 카운터 초기화
            consecutive_waits = 0
            execute_action(decision, self.log_signal)
            time.sleep(1.5)  # 행동 후 화면 안정화 대기
        else:
            self.log_signal.emit(f"\n== 최대 턴({max_turns}) 도달. 자율 실행을 종료합니다. ==")
        
class InitialSceneWorker(QThread):
    log_signal = Signal(str)
    
    def run(self):
        original_img = capture_screen()
        original_img.save("ai_vision_debug.jpg")
        
        scene = describe_scene(original_img)
        self.log_signal.emit(f"--- [최초 상황 보고] ---\n{scene}\n-----------------------")
        self.log_signal.emit("원하시는 명령을 입력하고 [명령 실행] 버튼을 눌러주세요.")

# ================= GUI =================

class AgentGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI 게임 에이전트 (PySide6)")
        self.resize(400, 400)
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        
        self.state = "WAITING"
        self.reference_image = None
        
        self.profiles = load_game_profiles()
        
        self.init_ui()
        self.update_profile_dropdown()
        
        # Background Monitoring
        self.monitor_worker = MonitoringWorker(self)
        self.monitor_worker.log_signal.connect(self.log_message)
        self.monitor_worker.scene_changed_signal.connect(self.on_scene_changed)
        self.monitor_worker.start()
        
        # Initial Scene Desc
        self.initial_worker = InitialSceneWorker()
        self.initial_worker.log_signal.connect(self.log_message)
        self.initial_worker.start()
        
        self.log_message("앱이 실행되었습니다. 최초 화면을 분석합니다...")
        
    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # Top Frame
        top_layout = QHBoxLayout()
        top_layout.addWidget(QLabel("게임 프로필:"))
        
        self.profile_combo = QComboBox()
        self.profile_combo.currentTextChanged.connect(self.on_profile_change)
        top_layout.addWidget(self.profile_combo, 1)
        
        self.add_profile_btn = QPushButton("새 프로필 추가")
        self.add_profile_btn.clicked.connect(self.on_add_profile)
        top_layout.addWidget(self.add_profile_btn)
        
        main_layout.addLayout(top_layout)
        
        # Log Area
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        main_layout.addWidget(self.log_area, 1)
        
        # Bottom Frame
        bottom_layout = QVBoxLayout()
        
        # Mode Selection
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("작동 모드:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["학습모드", "실행모드"])
        self.mode_combo.setCurrentText("실행모드")
        self.mode_combo.currentTextChanged.connect(self.on_mode_change)
        mode_layout.addWidget(self.mode_combo)
        mode_layout.addStretch()
        bottom_layout.addLayout(mode_layout)
        
        bottom_layout.addWidget(QLabel("에이전트에게 내릴 명령 (자동화 시 사용됨):"))
        self.cmd_input = QTextEdit()
        self.cmd_input.setFixedHeight(60)
        bottom_layout.addWidget(self.cmd_input)
        
        btn_layout = QHBoxLayout()
        self.exec_btn = QPushButton("▶ 자동 실행 (학습된 명령 실행)")
        self.exec_btn.setStyleSheet("background-color: lightblue; font-weight: bold; padding: 10px;")
        self.exec_btn.clicked.connect(self.on_execute_click)
        btn_layout.addWidget(self.exec_btn, 1)
        
        self.save_cmd_btn = QPushButton("명령을 프로필에 저장")
        self.save_cmd_btn.clicked.connect(self.on_save_command)
        btn_layout.addWidget(self.save_cmd_btn)
        
        # 초기 모드 반영
        self.on_mode_change(self.mode_combo.currentText())
        
        bottom_layout.addLayout(btn_layout)
        main_layout.addLayout(bottom_layout)
        
    def log_message(self, msg):
        self.log_area.append(msg)
        # Scroll to bottom is automatic with append
        print(msg)
        
    def update_profile_dropdown(self):
        names = list(self.profiles.keys())
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(names)
        self.profile_combo.blockSignals(False)
        
        if names:
            self.profile_combo.setCurrentIndex(0)
            self.on_profile_change(names[0])
            
    def on_profile_change(self, name):
        global current_game_profile_name, current_game_profile_instruction
        if not name: return
        
        current_game_profile_name = name
        profile_data = self.profiles.get(name, {})
        
        if isinstance(profile_data, str):
            profile_data = {"instruction": profile_data, "saved_command": ""}
            self.profiles[name] = profile_data
            
        current_game_profile_instruction = profile_data.get("instruction", "")
        saved_cmd = profile_data.get("saved_command", "")
        
        self.cmd_input.setPlainText(saved_cmd)
        self.log_message(f"프로필 변경됨: {name}")

    def on_add_profile(self):
        new_name, ok = QInputDialog.getText(self, "새 프로필 추가", "새로운 게임(프로필)의 이름을 입력하세요:")
        if not ok or not new_name.strip(): return
        
        new_instruction, ok = QInputDialog.getText(self, "지시사항 입력", f"'{new_name}'에서 AI가 명심해야 할 특수 규칙/지시사항을 입력하세요:")
        if not ok: return
        
        self.profiles[new_name] = {
            "instruction": new_instruction,
            "saved_command": ""
        }
        save_game_profiles(self.profiles)
        
        self.update_profile_dropdown()
        self.profile_combo.setCurrentText(new_name)
        self.log_message(f"새 게임 프로필 '[{new_name}]'이(가) 추가되었습니다.")
        
    def on_save_command(self):
        name = self.profile_combo.currentText()
        if not name:
            self.log_message("[경고] 프로필이 선택되지 않았습니다.")
            return
            
        current_cmd = self.cmd_input.toPlainText().strip()
        profile_data = self.profiles.get(name, {})
        
        if isinstance(profile_data, str):
            profile_data = {"instruction": profile_data}
            
        profile_data["saved_command"] = current_cmd
        self.profiles[name] = profile_data
        save_game_profiles(self.profiles)
        
        self.log_message(f"명령어가 [{name}] 프로필에 저장되었습니다.")
        
    def on_mode_change(self, mode):
        if mode == "학습모드":
            self.exec_btn.setText("▶ 학습 저장 (화면+명령 저장)")
            self.exec_btn.setStyleSheet("background-color: #90EE90; font-weight: bold; padding: 10px;")
            self.cmd_input.setEnabled(True)
            self.cmd_input.setPlaceholderText("학습시킬 명령어를 입력하세요...")
        else:
            self.exec_btn.setText("▶ 자동 실행 (학습된 명령 실행)")
            self.exec_btn.setStyleSheet("background-color: lightblue; font-weight: bold; padding: 10px;")
            self.cmd_input.setEnabled(False)
            self.cmd_input.setPlaceholderText("실행모드: 학습된 명령이 자동으로 실행됩니다")

    def on_execute_click(self):
        if self.state == "EXECUTING":
            self.log_message("[안내] 현재 명령 처리 중입니다. 완료될 때까지 기다려주세요.")
            return
        
        mode = self.mode_combo.currentText()
        category = self.profile_combo.currentText()
        
        if mode == "학습모드":
            user_input = self.cmd_input.toPlainText().strip()
            if not user_input:
                self.log_message("\n[경고] 학습시킬 명령어를 입력해주세요!")
                return
        else:
            # 실행모드: 저장된 학습 데이터를 자동 실행
            user_input = ""  # 실행모드에서는 입력 불필요
        
        self.state = "EXECUTING"
        
        self.action_worker = ActionWorker(user_input, mode, category)
        self.action_worker.log_signal.connect(self.log_message)
        self.action_worker.finished_signal.connect(self.on_action_finished)
        self.action_worker.start()
        
    def on_action_finished(self):
        # 학습 모드 종료시 계속 대기 모드로, 
        # 실행 모드 종료시는 모니터링 모드 시작.
        mode = self.mode_combo.currentText()
        if mode == "실행모드":
            self.reference_image = capture_screen() # 행동 후 기준 이미지 갱신
            self.state = "MONITORING"
            self.log_message("== 행동 완료. 새로운 상황 변화를 감시(3초 주기)합니다... ==")
        else:
            self.state = "WAITING"
            self.log_message("== 학습 모드 완료. 대기 중... ==")

    def on_scene_changed(self, grid_img, scene):
        self.log_message(f"--- [새로운 상황 보고] ---\n{scene}\n--------------------------")
        self.log_message("\n▶ 상황이 변했습니다! 새로운 명령을 내려주세요.")

    def closeEvent(self, event):
        self.monitor_worker.stop()
        self.monitor_worker.wait(1000)
        os._exit(0)

if __name__ == "__main__":
    app = QApplication([])
    window = AgentGUI()
    window.show()
    app.exec()
