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
from moviepy import ImageClip, AudioFileClip, TextClip, CompositeVideoClip
import moviepy.video.fx as vfx
from PIL import Image
import io

# 加载环境变量
load_dotenv()

# ================= 配置区 =================
CONFIG = {
    "KIMI_API_KEY": os.getenv("KIMI_API_KEY"),
    "OUTPUT_DIR": "./outputs",
    "VOICE": "zh-CN-XiaoxiaoNeural",
    "RESOLUTION": (1080, 1920)
}

if not CONFIG["KIMI_API_KEY"]:
    print("[!] 错误: 请在 .env 文件中配置 KIMI_API_KEY")

os.makedirs(CONFIG["OUTPUT_DIR"], exist_ok=True)
client = OpenAI(
    api_key=CONFIG["KIMI_API_KEY"],
    base_url="https://oneapi.qunhequnhe.com/v1/",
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
            try:
                # 淘宝详情页或店铺首页
                await page.goto(shop_url, wait_until="domcontentloaded", timeout=60000)
                # 等待商品列表可能出现的节点
                try:
                    await page.wait_for_selector(".item, .dl-item, .item-name, img", timeout=10000)
                except:
                    pass
                print(f"[*] 当前页面 URL: {page.url}")
            except Exception as e:
                print(f"[!] 访问超时或出错，尝试继续执行: {e}")

            await asyncio.sleep(random.uniform(5, 8))

            # 模拟滚动以触发懒加载
            for _ in range(5):
                await page.evaluate("window.scrollBy(0, 1000)")
                await asyncio.sleep(1)

            products = []

            # 淘宝店铺首页典型的商品项选择器
            items = await page.query_selector_all("//div[contains(@class, 'item')] | //dl[contains(@class, 'item')]")
            print(f"[*] 找到 {len(items)} 个候选节点")

            for item in items:
                if len(products) >= 5: break
                try:
                    # 寻找大图
                    img_el = await item.query_selector("img")
                    if not img_el: continue

                    # 淘宝常用的懒加载属性
                    img_url = (await img_el.get_attribute("data-ks-lazyload") or
                               await img_el.get_attribute("data-src") or
                               await img_el.get_attribute("src"))

                    if not img_url: continue
                    if img_url.startswith("//"): img_url = "https:" + img_url

                    # 过滤掉头像、图标等小图
                    if any(x in img_url.lower() for x in ["avatar", "icon", "logo", "assets", "gif"]): continue

                    # 提取标题
                    title_text = ""
                    # 寻找包含标题的 a 标签
                    title_el = await item.query_selector("a.item-name, a.title, .item-name, .title")
                    if title_el:
                        title_text = (await title_el.inner_text()).strip()

                    if not title_text:
                        # 尝试从 img 的 alt 属性获取
                        title_text = (await img_el.get_attribute("alt") or "").strip()

                    if not title_text or len(title_text) < 4:
                        continue

                    # 提取价格
                    price_text = "查看详情"
                    price_el = await item.query_selector(".price, .c-price, .j_Price")
                    if price_el:
                        price_text = (await price_el.inner_text()).strip()

                    products.append({
                        "title": title_text[:60],
                        "img_url": img_url,
                        "price": price_text
                    })
                except:
                    continue

            # 如果还是没找到，尝试直接抓取所有大图并赋予占位标题（最后手段）
            if not products:
                print("[*] 正在尝试最后手段：抓取所有大图...")
                imgs = await page.query_selector_all("img")
                for img in imgs:
                    if len(products) >= 5: break
                    src = await img.get_attribute("src") or await img.get_attribute("data-src")
                    if not src: continue
                    if src.startswith("//"): src = "https:" + src
                    # 过滤掉尺寸太小的图片（通常商品图较大）
                    width = await img.get_attribute("width")
                    if width and int(width) < 100: continue

                    products.append({
                        "title": "精选好物",
                        "img_url": src,
                        "price": "爆款"
                    })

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
            # 转换为兼容的 JPEG 格式
            with Image.open(img_path) as img:
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")
                img_byte_arr = io.BytesIO()
                img.save(img_byte_arr, format='JPEG')
                base64_image = base64.b64encode(img_byte_arr.getvalue()).decode('utf-8')

            response = client.chat.completions.create(
                model="moonshot-v1-8k-vision",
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

            # 1. 背景主图 (简化版，避开 v2 动态 resize 问题)
            base_img = (ImageClip(img_path)
                        .with_duration(duration)
                        .resized(height=CONFIG["RESOLUTION"][1]))

            video_bg = base_img.with_fps(30).with_position('center')

            # 2. 标题和字幕
            try:
                # v2 中 TextClip 参数有所变化
                title_clip = (TextClip(text=script_data['hook'], font_size=70, color='yellow',
                                       method='caption', size=(900, None))
                              .with_duration(duration)
                              .with_position(('center', 250)))

                sub_clip = (TextClip(text=script_data['script'], font_size=45, color='white',
                                     method='caption', size=(900, None))
                            .with_duration(duration)
                            .with_position(('center', 1400)))

                clips = [video_bg, title_clip, sub_clip]
            except Exception as te:
                print(f"[!] 字幕生成失败: {te}")
                clips = [video_bg]

            # 3. 设置音频
            final_audio = audio

            # 4. 输出
            final_video = CompositeVideoClip(clips, size=CONFIG["RESOLUTION"])
            final_video = final_video.with_audio(final_audio)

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
