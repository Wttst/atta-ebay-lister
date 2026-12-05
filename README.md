# Atta Mobile Cloud eBay Lister

Mobile browser se direct apni eBay store par optimized & policy-safe listings publish karne ke liye cloud-ready tool.

## Mobile Par Chalane Ka Tareeka (Free Cloud Hosting)
1. **GitHub par upload karein:** Is folder (`atta_ebay_cloud`) ki files apne private GitHub repo mein upload karein (mobile browser se bhi upload ho jati hain).
2. **Render.com par Free Deploy karein:**
   - [render.com](https://render.com/) par free account banayein -> **New +** -> **Web Service** -> apna GitHub repo select karein.
   - Start Command: `python3 app.py` (ya `render.yaml` khud detect ho jayega).
   - Deploy hone ke baad Render aap ko aik private URL dega (jaise `https://atta-ebay-lister.onrender.com`).
3. **Mobile Browser mein Kholein:**
   - Apne phone ke Chrome/Safari mein woh URL kholein (Add to Home Screen kar lein to bilkul app ban jayegi).
   - **API Settings** tab mein apni `developer.ebay.com` keys (`Client ID`, `Client Secret`, `Refresh Token`, aur `Policy IDs`) save karein.
4. **Direct List Karein:**
   - AliExpress link paste karein -> **Auto-Fetch** dabayein (agar AliExpress captcha de to Title/Price paste karein).
   - **10-Step Policy Guard** aur **Profit Calculator** khud check kar lenge.
   - Pehle **Create Draft on eBay (Safe)** test karein, phir **Publish LIVE on My Store** use karein!
