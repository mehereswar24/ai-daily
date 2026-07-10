import os

html_path = 'C:/Users/Mehereswar/Desktop/ai-daily/digest/templates/digest.html.j2'
if os.path.exists(html_path):
    with open(html_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    for i in range(988, min(1045, len(lines))):
        print(f"Line {i+1}: {lines[i].rstrip()}")
else:
    print("HTML file does not exist")
