# AI 毒舌网红店上新自动化生成系统

这个系统可以自动抓取淘宝/天猫店铺的上新商品，利用 Kimi (Moonshot AI) 的多模态能力生成毒舌锐评文案，并自动合成带有配音和字幕的短视频。

## 核心功能
- **Scraper**: 使用 Playwright 抓取店铺商品图。
- **AI Critic**: Kimi (`moonshot-v1-8k-vision-preview`) 图像识别 + 毒舌文案生成。
- **TTS**: 使用 `edge-tts` 生成高辨识度的毒舌女声。
- **Video Generator**: 使用 MoviePy 合成 9:16 竖屏视频，带 Ken Burns 缩放效果和字幕。

## 环境要求
- Python 3.8+
- [ImageMagick](https://imagemagick.org/) (MoviePy 生成字幕必须)
- FFmpeg (通常随 MoviePy 安装或需手动安装)

## 安装步骤

1. **克隆仓库**:
   ```bash
   git clone <repo_url>
   cd toxic-shop-ai
   ```

2. **安装依赖**:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

3. **配置环境**:
   - 将 `.env.example` 重命名为 `.env`。
   - 在 `.env` 中填入你的 `KIMI_API_KEY` (Moonshot AI)。
   - 准备一个背景音乐文件 `background_music.mp3` 放在根目录（可选）。

## 使用方法
运行主程序：
```bash
python main.py
```
根据提示输入店铺 URL 即可开始自动化生产。

## 注意事项
- 淘宝的选择器经常更新，如果抓取不到商品，请检查 `main.py` 中的 `TaobaoScraper` 选择器部分。
- 如果没有安装 ImageMagick，视频将只有图像和音频，没有文字字幕。
