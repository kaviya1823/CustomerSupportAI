from typing import List, Dict
import requests
from config.settings import logger

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    logger.warning("[External Search] beautifulsoup4 library not found. Scraping fallbacks will be unavailable.")
    HAS_BS4 = False

try:
    from duckduckgo_search import DDGS
    HAS_DDGS = True
except ImportError:
    logger.warning("[External Search] duckduckgo_search library not found. Will rely on direct scraping fallbacks.")
    HAS_DDGS = False

def search_web_external(query: str, max_results: int = 3) -> List[Dict[str, str]]:
    """
    Retrieves web search results using duckduckgo-search.
    If the library fails, is missing, or times out, falls back to directly scraping DDG Lite.
    Returns a list of dictionaries with 'title', 'url', and 'body'.
    """
    logger.info(f"[External Search] Searching web for: '{query}'")
    
    # Method 1: Use duckduckgo-search package if available
    if HAS_DDGS:
        try:
            with DDGS() as ddgs:
                results = []
                for r in ddgs.text(query, max_results=max_results):
                    results.append({
                        "title": r.get("title", ""),
                        "url": r.get("href", ""),
                        "body": r.get("body", "")
                    })
                if results:
                    logger.info(f"[External Search] Search succeeded via DDGS library with {len(results)} results.")
                    return results
        except Exception as e:
            logger.warning(f"[External Search] DDGS library search failed: {str(e)}. Attempting DDG Lite scraping fallback...")

    # Method 2: Fallback direct scrape of DDG Lite
    if not HAS_BS4:
        logger.warning("[External Search] Scraping fallback bypassed because beautifulsoup4 is not installed.")
        return []

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    try:
        url = "https://lite.duckduckgo.com/lite/"
        # We perform a POST request to search Lite
        response = requests.post(url, data={"q": query}, headers=headers, timeout=10.0)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            links = soup.find_all("a", class_="result-link")
            snippets = soup.find_all("td", class_="result-snippet")
            
            results = []
            for i in range(min(len(links), max_results)):
                results.append({
                    "title": links[i].get_text(strip=True),
                    "url": links[i].get("href", ""),
                    "body": snippets[i].get_text(strip=True) if i < len(snippets) else ""
                })
            if results:
                logger.info(f"[External Search] Scrape fallback succeeded with {len(results)} results.")
                return results
    except Exception as scrape_err:
        logger.error(f"[External Search] Scrape fallback failed: {str(scrape_err)}")
        
    return []
