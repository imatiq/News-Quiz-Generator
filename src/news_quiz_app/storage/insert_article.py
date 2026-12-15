import os
import hashlib
from contextlib import contextmanager
import mysql.connector

from config.db_config import MYSQL


@contextmanager
def _conn():
    conn = MYSQL()          # already an open connection
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_cat_id(cat_name, cursor):
    cursor.execute("SELECT id FROM categories WHERE slug = %s", (cat_name,))
    row = cursor.fetchone()
    if not row:
        raise ValueError(f"Unknown category: {cat_name!r}")
    return row[0]


def insert_article_in_db(article):
    content        = article["content"]
    title          = article["title"]
    source_url     = article["source_url"]
    category       = article["category"]
    published_date = article.get("publish_date") or article.get("published_date") or None
    content_hash   = hashlib.sha256(content.encode("utf-8")).hexdigest()

    with _conn() as conn:
        cursor = conn.cursor()
        cat_id = get_cat_id(category, cursor)
        cursor.execute(
            """
            INSERT INTO articles
                (url, title, content, published_at, category_id, content_hash)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (source_url, title, content, published_date, cat_id, content_hash),
        )
        # _conn already commits on successful exit; no need to call conn.commit() here
        return cursor.lastrowid, f"listed {title}"
# article={"id": 436, "category": "Current Affairs", "publish_date": "2026-12-11 05:06:23+00:00", "title": "Betting scandal widens to 11,000 A/Cs", "content": "SBP governor says figure could rise; nine bank employees terminated\n\nCommittee members expressed concerns that the SBP’s investigation may lead to unnecessary trouble for businesses, PHOTO: FILE\n\nState Bank of Pakistan (SBP) Governor Jameel Ahmad revealed on Thursday that over 11,000 bank accounts were used in online betting and gambling, and the figure could jump further once the ongoing investigation is concluded, in a disclosure that suggests the scale of money laundering in Pakistan.\n\nAhmad made the statement during a meeting of the Senate Standing Committee on Finance, which has been scrutinising the issue and pushing various government bodies to cough up the true facts of the scandal. \"So far, around 11,000 bank accounts have been identified that were used for these activities, but we need one more month to complete the investigations,\" said Ahmad while sharing brief information with the standing committee.\n\nLast week, SBP Deputy Governor Mohammad Ali Malik had said that over 546 accounts had been identified that were used for betting and money laundering and these transactions were further layered. The figure has suddenly jumped from 546 to 11,000 accounts. Senate Standing Committee on Finance Chairman Senator Saleem Mandviwalla inquired about the quantum of money that was laundered through these accounts. But Ahmad said that the investigations were still going on and a final report would be presented to the committee in January.\n\nAhmad did not use the word money laundering during his brief remarks, but his deputy and the executive director had described the activity as money laundering during the last meeting.\n\nLast week, the SBP had informed the committee that over 2,000 online platforms were involved in gambling and betting, and they received money in bank accounts, which were then layered by moving money into multiple accounts, which is money laundering.\n\nMalik said the SBP had already handed over a list of over 500 bank accounts to the National Cyber Crime Investigation Agency (NCCIA) and these accounts had also been closed. The SBP governor said that banks have terminated nine employees who were involved in the scandal. But he did not share the names of the banks. He said that these online platforms were being operated from abroad and they opened accounts at the banks through their local agents.\n\nAhmad said that the list of bank accounts of a few companies has also been shared with the Securities and Exchange Commission of Pakistan (SECP).\n\nThe committee showed dissatisfaction with the performance of the NCCIA and the Financial Monitoring Unit (FMU).\n\nNCCIA Deputy Director Mehmoodul Hasan said that the agency was investigating 20 suspicious transaction reports, but he remained unable to share specific details about the accounts, individuals and the money involved despite repeated questions by the committee members. Last week, Malik said the SBP had already handed over a list of over 500 bank accounts to the NCCIA and these accounts had also been closed.\n\nThe NCCIA last week had said that on a monthly limit of up to Rs1 million in transactions, telco digital banks allowed billions of rupees in transactions without any check. The NCCIA previously said that telco digital banks were not performing the Know Your Client (KYC) function diligently.\n\nFMU Director General Mohammad Javed Ismail failed to impress the committee, prompting the chairman to say that the \"FMU was a dysfunctional organisation that did not have any idea of what was going on\".\n\nIsmail said that the FMU was not an investigation agency, and it also does not share any Suspicious Transaction Report (STR) with any entity but does provide investigation leads to various agencies.\n\nThe committee members expressed concerns that the SBP's investigation may lead to unnecessary trouble for businesses, as it has been a regular practice to freeze bank accounts even on minor issues.\n\nBut Ahmad said that the SBP closes any bank account only after first checking the facts.\n\n\"My company account was closed yesterday without any intimation about the allegation that someone deposited Rs1.5 million in the bank account and the bank did not check whether my company had anything to do with the payments,\" said Senator Talha Mehmood. The governor said that currently the authority to freeze bank accounts also rests with the Federal Board of Revenue (FBR), the Federal Investigation Agency (FIA) and the National Accountability Bureau (NAB). He said that these entities do not give reasons to the SBP before freezing any bank account.\n\nThe committee decided to constitute a sub-committee to discuss the issues related to FBR, to be convened by Mehmood along with members Senator Dilawar Khan and Senator Abdul Qadir. Mehmood listed the alleged corruption reports against the FBR officers that he would investigate.", "source_url": "https://tribune.com.pk/story/2644977/betting-scandal-widens-to-11000-acs"}
#
# insert_article_in_db(article)