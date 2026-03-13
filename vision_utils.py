from PIL import Image, ImageDraw, ImageFont

def draw_grid_on_image(image, grid_rows=20, grid_cols=36):
    """
    이미지 위에 grid_rows x grid_cols 바둑판(Grid)과 각 칸의 중앙 좌표/번호를 그립니다.
    해상도 비율에 맞춰 가로(열)를 더 많이 배치하여 정밀도를 높입니다.
    """
    draw = ImageDraw.Draw(image)
    width, height = image.size
    
    cell_width = width // grid_cols
    cell_height = height // grid_rows
    
    # 폰트 설정 (칸 크기에 맞춰 텍스트 크기 조정)
    try:
        font_size = max(8, int(min(cell_height, cell_width) * 0.35))
        font = ImageFont.truetype("arial.ttf", font_size)
    except IOError:
        font = ImageFont.load_default()
        
    # 투명도를 지원하는 임시 이미지(알파 채널) 생성 (그리드 선을 반투명하게 그리기 위함)
    overlay = Image.new('RGBA', image.size, (255, 255, 255, 0))
    draw_overlay = ImageDraw.Draw(overlay)

    # 가로 선 그리기 (반투명 빨간색)
    for i in range(1, grid_rows):
        y = i * cell_height
        draw_overlay.line([(0, y), (width, y)], fill=(255, 0, 0, 100), width=1)
        
    # 세로 선 그리기 (반투명 빨간색)
    for j in range(1, grid_cols):
        x = j * cell_width
        draw_overlay.line([(x, 0), (x, height)], fill=(255, 0, 0, 100), width=1)
        
    # 각 그리드 칸 중앙에 번호 라벨 그리기
    cell_num = 1
    for i in range(grid_rows):
        for j in range(grid_cols):
            # 칸의 중앙점 계산
            center_x = (j * cell_width) + (cell_width // 2)
            center_y = (i * cell_height) + (cell_height // 2)
            
            text = str(cell_num)
            
            # 텍스트 길이 측정을 위해 bbox 사용
            bbox = font.getbbox(text) if hasattr(font, 'getbbox') else (0, 0, 10, 10)
            t_width = bbox[2] - bbox[0]
            t_height = bbox[3] - bbox[1]
            
            # AI 시야를 가리지 않도록 검은 배경 박스를 제거하고 반투명하게 그리기
            # 빨간색 작은 중심점 찍기
            draw_overlay.ellipse([center_x-1, center_y-1, center_x+1, center_y+1], fill=(255, 0, 0, 200))
            
            # 가독성을 위해 텍스트 뒤에 옅은 그림자만 추가
            text_x = center_x - (t_width / 2)
            text_y = center_y - (t_height / 2) - 2
            
            draw_overlay.text((text_x + 1, text_y + 1), text, fill=(0, 0, 0, 150), font=font)
            # 텍스트 그리기 (노란색, 반투명)
            draw_overlay.text((text_x, text_y), text, fill=(255, 255, 0, 200), font=font)
            
            cell_num += 1
            
    # 원본 이미지에 반투명 오버레이 합성
    image = image.convert("RGBA")
    combined = Image.alpha_composite(image, overlay)
    
    # 마지막에 RGB로 다시 변환 (grid_rows, grid_cols도 함께 반환)
    return combined.convert("RGB"), cell_width, cell_height
