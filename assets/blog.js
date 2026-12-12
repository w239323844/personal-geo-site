(async () => {
  const filters = document.querySelector('#filters');
  const query = document.querySelector('#query');
  const category = document.querySelector('#category');
  const tag = document.querySelector('#tag');
  const status = document.querySelector('#search-status');
  const cards = [...document.querySelectorAll('[data-post]')];
  const normalize = value => value.normalize('NFKC').toLocaleLowerCase('zh-CN');

  try {
    const response = await fetch('search-index.json');
    if (!response.ok) throw new Error('Search index unavailable');
    const posts = await response.json();
    const bySlug = new Map(posts.map(post => [post.slug, {
      ...post,
      keywords: normalize([post.title, post.summary, post.author, post.category, ...post.tags, post.text].join(' ')),
    }]));
    if (cards.some(card => !bySlug.has(card.dataset.post))) throw new Error('Search index is out of date');

    for (const [select, values] of [
      [category, posts.map(post => post.category)],
      [tag, posts.flatMap(post => post.tags)],
    ]) {
      for (const value of [...new Set(values)].sort((a, b) => a.localeCompare(b, 'zh-CN'))) {
        select.add(new Option(value, value));
      }
    }

    function filter() {
      const terms = normalize(query.value).trim().split(/\s+/).filter(Boolean);
      let visible = 0;
      for (const card of cards) {
        const post = bySlug.get(card.dataset.post);
        const match = (!category.value || post.category === category.value)
          && (!tag.value || post.tags.includes(tag.value))
          && terms.every(term => post.keywords.includes(term));
        card.hidden = !match;
        if (match) visible++;
      }
      status.textContent = visible ? `共 ${visible} 篇文章` : '没有符合条件的文章。';
    }

    query.addEventListener('input', filter);
    category.addEventListener('change', filter);
    tag.addEventListener('change', filter);
    filters.hidden = false;
    filter();
  } catch {
    status.textContent = '搜索暂不可用，可浏览下方全部文章。';
  }
})();
