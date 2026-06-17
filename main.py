import base64
import os

import ebooklib

from ebooklib import epub
from bs4 import BeautifulSoup

from et_pair_highlight import inject_et_pair_highlight
from et_reader_settings import inject_et_reader_settings
from et_sentence_align import align_et_pairs_in_soup
from et_toc_sidebar import (
    TOC_SCRIPT_ID,
    TOC_STYLE_ID,
    load_toc_sidebar_css,
    load_toc_sidebar_js,
)


def make_toc(book: epub.EpubBook, toc: list, href2id: dict, level=0):
    lst = ''
    indent = '  ' * level
    for link in toc:
        if isinstance(link, epub.Link):
            href = process_toc_link(book, href2id, link)
            item = f'{indent}<li><a id="toc_{href}" href="#{href}">{link.title}</a></li>'
            print(' '*level, link.title, href)
        elif isinstance(link, tuple):
            section, sub_toc = link
            href = process_toc_link(book, href2id, section)
            print(' '*level, section.title, href)
            sub_item = make_toc(book, sub_toc, href2id, level+1)
            item = f'{indent}<li><a id="toc_{href}" href="#{href}">{section.title}</a>{sub_item}</li>'
        lst += indent + item + '\n'
    style = ""
    if level == 0:
        style = "text-align: left;"
    return f'\n{indent}<ul style="{style}">\n{lst}{indent}</ul>\n'


def process_toc_link(book: epub.EpubBook, href2id: dict, link: epub.Link):
    href, _, anchor = link.href.partition('#')
    item_id = href2id[href]
    section = book.get_item_with_id(item_id)
    soup = BeautifulSoup(section.content, "html.parser")
    anchor_element = soup.find(id=f"{anchor}")

    if len(anchor) == 0 or anchor_element.name == 'body':
        # 处理 src="OEBPS/Text/05_Dedication.xhtml" 这种情况
        jump_to_id = item_id
    else:
        # 处理 src="text/part0001.html#filepos14956" 这种情况
        # filepos14956 可能是 body 的 id
        jump_to_id = f"{item_id}_{anchor}"

    return jump_to_id


def process_images(soup, img_tags: dict):
    """
    处理 HTML 中的所有图片标签（`img`）。
    - 替换 `src` 属性。
    - 根据是否有 `class` 属性来设置 `style`。
    """
    for img_element in soup.find_all("img"):
        src = img_element.get('src')
        if not src:
            continue

        mapped = img_tags.get(src) or img_tags.get(os.path.basename(src))
        if mapped is None:
            # Some EPUBs reference images that are not present in the manifest.
            # Keep the original src so the conversion can still complete.
            print(f"Warning: image not found in manifest: {src}")
            continue

        img_element['src'] = mapped

        if img_element.get('class') is not None and img_element.parent.get('class') is not None:
            img_element['style'] = ""
            img_element.parent['style'] = "max-height: none"
        elif img_element.get('class') is not None:
            img_element['style'] = ""
        else:
            img_element['style'] = "width: auto; max-width: 100%; height: auto;"


def process_ids(soup, item_id):
    """
    为 HTML 中所有带有 `id` 属性的元素添加前缀，以确保 ID 的唯一性。
    """
    for id_element in soup.css.select('*[id]'):
        id_element['id'] = f"{item_id}_{id_element['id']}"


def process_hrefs(soup, href2id: dict, item_id):
    """
    处理 HTML 中的所有链接（`href`）属性，将其转换为内部锚点链接。
    - 如果链接包含 `#`，则处理锚点使其和 process_id 一致。
    - 如果链接是文件路径，则转换为相应的 ID。
      比如 href="text/part0001.html#filepos17362"中"text/part0001.html"是 manifest 的 item
      获取其 item_id 变成"#{item_id}_filepos17362"
    - 如果链接是网址，则default不做处理
    """
    for href_element in soup.css.select('*[href]'):
        href = href_element['href']

        if '#' in href:
            href, anchor = href.split('#')
            if len(href) == 0:
                href_element['href'] = f'#{item_id}_{anchor}'
            else:
                href_element['href'] = '#' \
                    + ( href2id.get(href, None) \
                       or href2id.get(os.path.basename(href), None) or href ) \
                    + "_" + anchor
        elif (href in href2id) or (os.path.basename(href) in href2id):
            href_element['href'] = '#' \
                + ( href2id.get(href, None) \
                    or href2id.get(os.path.basename(href), None) )


def epub_to_html(epub_path, html_path):
    book: epub.EpubBook = epub.read_epub(epub_path)

    # book.items() manifest 中的所有 item
    # item.get_name() 是item.href；item.get_id() 是 item.id
    href2id = {item.get_name(): item.get_id() for item in book.get_items()} \
        | {os.path.basename(item.get_name()): item.get_id() for item in book.get_items()}
    book_toc = make_toc(book, book.toc, href2id)
    print(href2id)

    img_tags = {}
    css_content = ""
    js_content = ""
    for item in book.get_items():
        item_type = item.get_type()
        item_name = item.get_name()
        if item_type == ebooklib.ITEM_IMAGE or item_type == ebooklib.ITEM_COVER:
            if not item_name.lower().endswith(('.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.gif')):
                print(f'{item_name} seems not like image')
                continue
            img_data = base64.b64encode(item.get_content()).decode("utf-8")
            img_base64_data = f'data:image/{item.media_type.split("/")[-1]};base64,{img_data}'
            img_href = item_name
            if img_href not in img_tags:
                img_tags[img_href] = img_base64_data
                img_tags[os.path.basename(img_href)] = img_base64_data
        elif item_type == ebooklib.ITEM_STYLE:
            css_content += item.get_content().decode('utf-8') + '\n'
        elif item_type == ebooklib.ITEM_SCRIPT:
            js_content += item.get_content().decode('utf-8') + '\n'

    css_content = f'<style>{css_content}</style>'
    js_content = f'<script>{js_content}</script>'

    toc_sidebar_css = load_toc_sidebar_css()
    toc_sidebar_js = load_toc_sidebar_js()
    toc_style = f'\n<style id="{TOC_STYLE_ID}">\n{toc_sidebar_css}\n</style>\n'
    toc_sidebar = (
        '\n'
        '<aside id="et-toc-sidebar" data-et-toc-side="left" data-et-toc-state="collapsed" data-et-toc-ready="0">\n'
        '  <div class="et-toc-header">\n'
        '    <button type="button" id="et-toc-collapse-btn" class="et-toc-btn et-toc-collapse-btn">目录</button>\n'
        '    <button type="button" id="et-toc-side-btn" class="et-toc-btn et-toc-side-btn">右侧</button>\n'
        '    <button type="button" id="et-toc-highlight-btn" class="et-toc-btn et-toc-highlight-btn">禁用</button>\n'
        '  </div>\n'
        '  <nav class="et-toc-body" id="et-toc-sidebar-body" aria-label="Table of contents"></nav>\n'
        '  <div class="et-toc-resizer" id="et-toc-resizer" aria-hidden="true"></div>\n'
        '</aside>\n'
    )
    toc_top = f'\n<div id="et-toc-top">\n{book_toc}\n</div>\n'
    toc_script = f'\n<script id="{TOC_SCRIPT_ID}">\n{toc_sidebar_js}\n</script>\n'

    # Responsive media: prevent a wide cover image (or any image) from expanding the page width on mobile.
    # Use `!important` to override EPUB-provided CSS when necessary.
    responsive_style = (
        '\n<style id="et-responsive-style">\n'
        'html, body { max-width: 100% !important; overflow-x: hidden !important; }\n'
        '*, *::before, *::after { box-sizing: border-box; }\n'
        # Many EPUB styles set images to `display: inline` and wrap them in indented paragraphs.
        # That combination can shift the first (and only) line box to the right and create
        # a small horizontal overflow (desktop can scroll sideways; cover looks misaligned).
        'img { display: block !important; max-width: 100% !important; height: auto !important; margin-left: auto !important; margin-right: auto !important; }\n'
        'svg, video, canvas, iframe, embed, object { max-width: 100% !important; }\n'
        'pre { max-width: 100%; overflow-x: auto; }\n'
        'table { max-width: 100%; }\n'
        'p { overflow-wrap: anywhere !important; word-break: break-word !important; }\n'
        'p a { overflow-wrap: anywhere !important; word-break: break-all !important; }\n'
        '@media (max-width: 768px) {\n'
        '  .et-epub-body { margin-left: 0 !important; margin-right: 0 !important; }\n'
        '}\n'
        '</style>\n'
    )

    book_content = ""
    for item_id, linear in book.spine:
        item = book.get_item_with_id(item_id) # 这里基本都是一章一章的，但是一章还可能会有子章节，目录怎么定位到子章节呢
        content = item.get_body_content().decode("utf-8")
        soup = BeautifulSoup(content, "html.parser")

        process_images(soup, img_tags)
        process_ids(soup, item_id)
        process_hrefs(soup, href2id, item_id)

        # 添加目录锚点
        book_content += f'<a id="{item_id}" href="#{item_id}">#</a>'
        book_content += f'<a href="#toc_{item_id}">↩</a>'

        # Avoid nested `<body>` tags in the final single-document HTML.
        # Some EPUBs return a full `<body ...>...</body>` snippet here. We keep the
        # original body attributes (class/style/lang/...) by transferring them onto
        # a wrapper `<div>`.
        if soup.body is not None:
            wrapper = soup.new_tag("div")
            try:
                wrapper.attrs = dict(soup.body.attrs)
            except Exception:
                pass

            # Mark this as a section wrapper so we can normalize mobile layout via CSS.
            try:
                existing_class = wrapper.get("class")
                if existing_class is None:
                    wrapper["class"] = ["et-epub-body"]
                else:
                    # BeautifulSoup stores `class` as a list, but be defensive.
                    if isinstance(existing_class, str):
                        existing_list = [existing_class]
                    else:
                        existing_list = list(existing_class)
                    if "et-epub-body" not in existing_list:
                        existing_list.append("et-epub-body")
                    wrapper["class"] = existing_list
            except Exception:
                pass

            for child in list(soup.body.contents):
                wrapper.append(child.extract())
            book_content += str(wrapper)
        else:
            book_content += soup.prettify()

    # Build a complete HTML document and declare UTF-8 early.
    # Many mobile browsers/viewers rely on an early `<meta charset>` (within the first ~1KB)
    # when opening local files; without it, Chinese text may appear garbled.
    html_content = (
        "<!DOCTYPE html>\n"
        "<html>\n"
        "<head>\n"
        "<meta charset=\"utf-8\"/>\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"/>\n"
        + css_content
        + responsive_style
        + toc_style
        + "\n</head>\n"
        "<body>\n"
        + toc_sidebar
        + toc_top
        + "\n"
        + book_content
        + "\n"
        + js_content
        + toc_script
        + "\n</body>\n"
        "</html>\n"
    )

    soup = BeautifulSoup(html_content, "html.parser")
    body = soup.find("body")
    if body is not None:
        body["style"] = "text-align: left;"

    # Optional: semantic sentence alignment for `.et-src/.et-tr` within the same `et-pair-xxx` paragraph pair.
    # Requires `sentence-transformers` to be installed; otherwise this step is skipped.
    if align_et_pairs_in_soup is not None and soup.select_one('.et-src') and soup.select_one('.et-tr'):
        try:
            # You can override the default model by setting:
            # - ET_SENTENCE_ALIGN_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
            # - or a local folder path that contains a downloaded HF model
            model_override = os.environ.get("ET_SENTENCE_ALIGN_MODEL")
            max_group_override = os.environ.get("ET_SENTENCE_ALIGN_MAX_GROUP")
            max_group = int(max_group_override) if max_group_override else None
            show_progress = os.environ.get("ET_SENTENCE_ALIGN_PROGRESS", "1") != "0"
            encode_bs_override = os.environ.get("ET_SENTENCE_ALIGN_ENCODE_BATCH_SIZE")
            chunk_sent_override = os.environ.get("ET_SENTENCE_ALIGN_CHUNK_MAX_SENTENCES")
            encode_bs = int(encode_bs_override) if encode_bs_override else None
            chunk_max_sentences = int(chunk_sent_override) if chunk_sent_override else None
            if model_override:
                if max_group is not None:
                    aligned_pairs = align_et_pairs_in_soup(
                        soup,
                        model_name=model_override,
                        max_group=max_group,
                        show_progress=show_progress,
                        encode_batch_size=encode_bs or 64,
                        chunk_max_sentences=chunk_max_sentences or 2048,
                    )
                else:
                    aligned_pairs = align_et_pairs_in_soup(
                        soup,
                        model_name=model_override,
                        show_progress=show_progress,
                        encode_batch_size=encode_bs or 64,
                        chunk_max_sentences=chunk_max_sentences or 2048,
                    )
            else:
                if max_group is not None:
                    aligned_pairs = align_et_pairs_in_soup(
                        soup,
                        max_group=max_group,
                        show_progress=show_progress,
                        encode_batch_size=encode_bs or 64,
                        chunk_max_sentences=chunk_max_sentences or 2048,
                    )
                else:
                    aligned_pairs = align_et_pairs_in_soup(
                        soup,
                        show_progress=show_progress,
                        encode_batch_size=encode_bs or 64,
                        chunk_max_sentences=chunk_max_sentences or 2048,
                    )
            print(f"Aligned {aligned_pairs} bilingual paragraph pair(s).")
        except Exception as exc:
            print(f"Sentence alignment skipped: {exc}")
    html_content = soup.prettify()

    # Inject reading settings UI (theme, font size, line height).
    html_content = inject_et_reader_settings(html_content)

    # Enable click-to-highlight for `.et-src/.et-tr` pairs (shared `et-pair-xxx` class).
    html_content = inject_et_pair_highlight(html_content)

    with open(html_path, "w", encoding="utf-8") as html_file:
        html_file.write(html_content)



if __name__ == "__main__":
    epub_path = r".\Tiny Experiments_ How to Live F - Anne-Laure Le Cunff.epub"

    epub_to_html(epub_path, 'output.html')
