import base64
import os
import json
import asyncio
import random
import requests
from dotenv import load_dotenv
from playwright.async_api import async_playwright
from openai import OpenAI
import edge_tts
from moviepy.editor import (
    ImageClip, AudioFileClip, TextClip, CompositeVideoClip, vfx
)

# 加载环境变量
load_dotenv()

# ================= 配置区 =================
CONFIG = {
    "KIMI_API_KEY": os.getenv("KIMI_API_KEY"),
    "OUTPUT_DIR": "./outputs",
    "BGM_PATH": os.getenv("BGM_PATH", "background_music.mp3"),
    "VOICE": "zh-CN-XiaoxiaoNeural",
    "RESOLUTION": (1080, 1920)
}

if not CONFIG["KIMI_API_KEY"]:
    print("[!] 错误: 请在 .env 文件中配置 KIMI_API_KEY")

os.makedirs(CONFIG["OUTPUT_DIR"], exist_ok=True)
client = OpenAI(
    api_key=CONFIG["KIMI_API_KEY"],
    base_url="https://api.moonshot.cn/v1",
)

# ================= 模块 1: 数据抓取 (Scraper) =================
class TaobaoScraper:
    async def get_products(self, shop_url):
        async with async_playwright() as p:
            # 模拟真实浏览器
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            print(f"[*] 正在访问店铺: {shop_url}")
            await page.goto(shop_url, wait_until="networkidle")
            await asyncio.sleep(random.uniform(3, 5))

            # 模拟滚动加载更多商品
            for _ in range(3):
                await page.evaluate("window.scrollBy(0, 800)")
                await asyncio.sleep(1)

            products = []
            # 注意：淘宝/天猫的选择器经常变化，此处为示例
            # 实际使用时需要根据具体页面结构调整
            items = await page.query_selector_all(".item, .p-item, .product-item")

            print(f"[*] 找到 {len(items)} 个候选商品")

            for item in items[:5]:
                try:
                    title_el = await item.query_selector(".title, .name")
                    img_el = await item.query_selector("img")
                    price_el = await item.query_selector(".price, .p-price")

                    if title_el and img_el:
                        img_url = await img_el.get_attribute("src")
                        if not img_url.startswith("http"):
                            img_url = "https:" + img_url

                        products.append({
                            "title": (await title_el.inner_text()).strip(),
                            "img_url": img_url,
                            "price": (await price_el.inner_text()).strip() if price_el else "未知"
                        })
                except Exception as e:
                    print(f"[!] 抓取单个商品失败: {e}")
                    continue

            await browser.close()
            return products

# ================= 模块 2: 多模态锐评 (AI Critic) =================
class AICritic:
    def analyze_product(self, img_path, title, price):
        print(f"[*] AI 正在锐评: {title}")
        prompt = f"""
        你是一个拥有百万粉丝的毒舌时尚博主，说话阴阳怪气，一针见血，极其挑剔。
        商品名称：{title}
        价格：{price}
        请观察图片，从面料廉价感、剪裁反人类、模特姿势扭曲、审美土味或价格虚高等角度进行疯狂吐槽。

        要求：
        1. 风格：口语化，阴阳怪气，多用反问和网络热梗（如“尊贵”、“大冤种”、“拼夕夕质感”等）。
        2. 长度：150-200字。
        3. 输出格式必须是严格的JSON，不要包含任何Markdown标记：
        {{
            "hook": "吸睛标题（如：这是给碳基生物穿的吗？）",
            "script": "毒舌锐评正文"
        }}
        """

        try:
            with open(img_path, "rb") as image_file:
                base64_image = base64.b64encode(image_file.read()).decode('utf-8')

            response = client.chat.completions.create(
                model="moonshot-v1-8k-vision-preview",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}"
                                },
                            },
                        ],
                    }
                ],
            )

            content = response.choices[0].message.content.strip()
            # 去除可能存在的 Markdown 格式
            if content.startswith("```json"):
                content = content[7:-3]
            elif content.startswith("```"):
                content = content[3:-3]

            return json.loads(content)
        except Exception as e:
            print(f"[!] AI 锐评生成失败: {e}")
            return {
                "hook": "设计鬼才又上新了",
                "script": f"这个{title}，看完我整个人都裂开了。这设计，这质感，真的是认真的吗？"
            }

# ================= 模块 3: 语音合成 (TTS) =================
async def generate_tts(text, output_path):
    print(f"[*] 正在生成语音: {output_path}")
    communicate = edge_tts.Communicate(text, CONFIG["VOICE"], rate="+10%")
    await communicate.save(output_path)
    return output_path

# ================= 模块 4: 视频合成 (Video Generator) =================
class VideoGenerator:
    def create_video(self, img_path, audio_path, script_data, output_path):
        print(f"[*] 正在合成视频: {output_path}")
        try:
            audio = AudioFileClip(audio_path)
            duration = audio.duration

            # 1. 背景主图 (Ken Burns 效果)
            base_img = (ImageClip(img_path)
                        .set_duration(duration)
                        .resize(height=CONFIG["RESOLUTION"][1]))

            # 计算居中位置
            base_img = base_img.set_position('center')

            # Ken Burns 动画
            video_bg = base_img.fx(vfx.resize, lambda t: 1.0 + 0.15 * (t / duration))
            video_bg = video_bg.set_fps(30).set_position('center')

            # 2. 标题和字幕 (注意：ImageMagick 必须安装)
            # 顶部标题
            try:
                title_clip = (TextClip(script_data['hook'], fontsize=70, color='yellow',
                                       font='Arial-Bold', method='caption', size=(900, None))
                              .set_duration(duration)
                              .set_position(('center', 250)))

                # 底部字幕
                sub_clip = (TextClip(script_data['script'], fontsize=45, color='white',
                                     font='Arial', method='caption', size=(900, None))
                            .set_duration(duration)
                            .set_position(('center', 1400)))

                clips = [video_bg, title_clip, sub_clip]
            except Exception as te:
                print(f"[!] 字幕生成失败 (可能未安装 ImageMagick): {te}")
                clips = [video_bg]

            # 3. 合成音频
            if os.path.exists(CONFIG["BGM_PATH"]):
                bgm = AudioFileClip(CONFIG["BGM_PATH"]).volumex(0.15).set_duration(duration)
                from moviepy.audio.AudioClip import CompositeAudioClip
                final_audio = CompositeAudioClip([audio, bgm])
            else:
                final_audio = audio

            # 4. 输出
            final_video = CompositeVideoClip(clips, size=CONFIG["RESOLUTION"])
            final_video = final_video.set_audio(final_audio)

            final_video.write_videofile(output_path, codec="libx264", audio_codec="aac", fps=30, threads=4)
        except Exception as e:
            print(f"[!] 视频合成失败: {e}")

# ================= 主流程 =================
async def main():
    shop_url = input("请输入店铺URL (或直接回车使用示例): ")
    if not shop_url:
        shop_url = "https://shop123456.taobao.com" # 占位符

    scraper = TaobaoScraper()
    critic = AICritic()
    generator = VideoGenerator()

    print("[1/4] 开始抓取商品信息...")
    products = await scraper.get_products(shop_url)

    if not products:
        print("[!] 未抓取到任何商品，请检查 URL 或选择器。")
        return

    for i, item in enumerate(products):
        print(f"\n>>> 正在处理第 {i+1}/{len(products)} 个商品: {item['title']}")
        try:
            item_id = f"product_{i+1}"
            img_path = os.path.join(CONFIG["OUTPUT_DIR"], f"{item_id}.jpg")
            audio_path = os.path.join(CONFIG["OUTPUT_DIR"], f"{item_id}.mp3")
            video_path = os.path.join(CONFIG["OUTPUT_DIR"], f"{item_id}.mp4")

            # 下载图片
            img_res = requests.get(item["img_url"], timeout=10)
            with open(img_path, 'wb') as f:
                f.write(img_res.content)

            # AI 分析
            script_data = critic.analyze_product(img_path, item["title"], item["price"])

            # 生成语音
            await generate_tts(script_data["script"], audio_path)

            # 生成视频
            generator.create_video(img_path, audio_path, script_data, video_path)

            print(f"[√] 视频已保存至: {video_path}")

        except Exception as e:
            print(f"[X] 处理商品出错: {e}")

if __name__ == "__main__":
    asyncio.run(main())
