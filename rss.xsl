<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="html" encoding="UTF-8" indent="yes"/>
  <xsl:template match="/">
    <html lang="zh-CN">
      <head>
        <meta charset="utf-8"/>
        <meta name="viewport" content="width=device-width,initial-scale=1"/>
        <title><xsl:value-of select="/rss/channel/title"/> · RSS 订阅</title>
        <style>
          :root{--paper:#f4f3ef;--ink:#181a19;--secondary:#555a56;--stroke:#dad9d2;--accent:#344d40}
          *{box-sizing:border-box}
          body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.85 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif;-webkit-font-smoothing:antialiased}
          .wrap{width:min(730px,100% - 36px);margin:56px auto 80px}
          .eyebrow{letter-spacing:.16em;font-size:.82rem;color:var(--secondary);text-transform:uppercase}
          h1{font-size:clamp(1.8rem,3vw,2.4rem);line-height:1.4;margin:10px 0 12px}
          .desc{color:var(--secondary);margin:0 0 24px}
          .box{padding:18px 20px;border:1px solid var(--stroke);background:#faf9f6;margin:20px 0 36px}
          .box p{margin:0 0 10px;font-size:.95rem;color:var(--secondary)}
          .feed-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
          code{padding:6px 10px;background:var(--paper);border:1px solid var(--stroke);font-size:.9rem;word-break:break-all}
          .btn{display:inline-block;padding:8px 16px;background:var(--ink);color:#fff;text-decoration:none;font-size:.9rem;border:0;cursor:pointer}
          .line{color:var(--accent);text-decoration:none;border-bottom:1px solid var(--stroke);padding-bottom:2px;font-size:.95rem}
          h2{font-size:1.25rem;margin:32px 0 14px;padding-bottom:10px;border-bottom:1px solid var(--stroke)}
          .item{padding:18px 0;border-bottom:1px solid var(--stroke)}
          .item h3{margin:4px 0 8px;font-size:1.15rem;line-height:1.5}
          .item h3 a{color:var(--ink);text-decoration:none}
          .item h3 a:hover{color:var(--accent)}
          .meta{font-size:.86rem;color:var(--secondary)}
          .item p{margin:0;color:var(--secondary);font-size:.96rem}
          .foot{margin-top:36px;display:flex;gap:18px;flex-wrap:wrap}
        </style>
      </head>
      <body>
        <main class="wrap">
          <div class="eyebrow">RSS Feed</div>
          <h1><xsl:value-of select="/rss/channel/title"/></h1>
          <p class="desc"><xsl:value-of select="/rss/channel/description"/></p>
          <section class="box">
            <p>这是一个标准 RSS 2.0 订阅源。复制下方地址到 Follow、NetNewsWire、Feedly 等阅读器即可自动获取更新：</p>
            <div class="feed-row">
              <code id="feed-url"><xsl:value-of select="/rss/channel/link"/>rss.xml</code>
              <a class="btn" href="index.html">回到首页</a>
              <a class="line" href="personal-services.html">找多管局帮忙</a>
            </div>
          </section>
          <h2>最近更新</h2>
          <xsl:for-each select="/rss/channel/item">
            <article class="item">
              <div class="meta"><xsl:value-of select="category"/> · <xsl:value-of select="pubDate"/></div>
              <h3><a><xsl:attribute name="href"><xsl:value-of select="link"/></xsl:attribute><xsl:value-of select="title"/></a></h3>
              <p><xsl:value-of select="description"/></p>
            </article>
          </xsl:for-each>
          <div class="foot">
            <a class="line" href="blog.html">全部文章</a>
            <a class="line" href="personal-services.html">多管局服务目录</a>
            <a class="line" href="about.html#contact">联系我</a>
          </div>
        </main>
      </body>
    </html>
  </xsl:template>
</xsl:stylesheet>
