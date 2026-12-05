
from pathlib import Path
from datetime import datetime
import re

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "docs/blog/posts"
INDEX_FILE = ROOT / "docs/index.md"

START = "<!-- BLOG_FEATURED_START -->"
END = "<!-- BLOG_FEATURED_END -->"


def read_post(path):
    content = path.read_text(encoding="utf-8")

    # Comprovar i extreure el frontmatter
    if not content.startswith("---\n"):
        return None

    parts = content.split("---", 2)
    if len(parts) < 3:
        return None

    metadata = parts[1]
    body = parts[2]

    # Llegir les metadades necessàries
    featured = re.search(
        r"^portada:\s*true\s*$", metadata, re.MULTILINE
    )

    date_match = re.search(
        r"^date:\s*(\d{4}-\d{2}-\d{2})\s*$",
        metadata,
        re.MULTILINE
    )

    if not featured or not date_match:
        return None

    try:
        date = datetime.strptime(date_match.group(1), "%Y-%m-%d")
    except ValueError:
        return None

    # Extreure el títol H1
    title_match = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
    if not title_match:
        return None

    title = title_match.group(1).strip()

    # Extreure la primera descripció després del títol
    description = ""
    after_title = body[title_match.end():]
    after_title = after_title.split("<!-- more -->")[0]

    for paragraph in re.split(r"\n\s*\n", after_title):
        paragraph = paragraph.strip()
        if paragraph and not paragraph.startswith("#"):
            description = paragraph.replace("\n", " ")
            break

    # Extreure les categories
    categories = re.search(
        r"^categories:\s*\n((?:\s+-\s+.*\n?)*)",
        metadata,
        re.MULTILINE
    )

    category_text = ""
    if categories:
        values = re.findall(r"^\s+-\s+(.+)$",
                            categories.group(1), re.MULTILINE)
        category_text = " · ".join(values)

    return {
        "date": date,
        "title": title,
        "description": description,
        "categories": category_text,
        "url": path.relative_to(ROOT / "docs").as_posix()
    }


def main():
    posts = []

    for path in POSTS_DIR.glob("*.md"):
        post = read_post(path)
        if post:
            posts.append(post)

    # Ordenar de més recent a més antic
    posts.sort(key=lambda post: post["date"], reverse=True)

    # Mostrar com a màxim tres publicacions
    posts = posts[:3]

    if posts:
        cards = ['<div class="grid cards" markdown>\n']

        for post in posts:
            date = post["date"].strftime("%d/%m/%Y")

            cards.extend([
                f"-   **{post['title']}**\n",
                "    ---\n",
                f"    {post['description']}\n",
                f"    <small>{date}",
                f" · {post['categories']}" if post["categories"] else "",
                "</small>\n",
                f"    [Llegir la publicació]({post['url']})\n"
            ])

        cards.append("\n</div>")
        generated = "".join(cards)
    else:
        generated = "Encara no hi ha publicacions destacades."

    index = INDEX_FILE.read_text(encoding="utf-8")

    pattern = re.escape(START) + r".*?" + re.escape(END)
    replacement = f"{START}\n{generated}\n{END}"

    updated, count = re.subn(
        pattern, replacement, index, flags=re.DOTALL
    )

    if count != 1:
        raise RuntimeError(
            "No s'han trobat exactament una vegada els marcadors "
            "de publicacions destacades a docs/index.md"
        )

    INDEX_FILE.write_text(updated, encoding="utf-8")
    print(f"Portada actualitzada: {len(posts)} publicacions destacades.")


if __name__ == "__main__":
    main()
