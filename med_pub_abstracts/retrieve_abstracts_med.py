#!/usr/bin/env python3
"""
Enhanced Abstract Retrieval with Separate Publications Table
Outputs:
1. Enriched professor data (original structure + enriched_publications)
2. Flattened publications table (one row per publication)
"""

import json
import time
import re
import requests
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('abstract_retrieval.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# API Configuration
RATE_LIMIT_DELAY = 1.0
MAX_RETRIES = 3
RETRY_DELAY = 3.0


class MultiAPIRetriever:
    """Retrieves abstracts using multiple APIs for maximum coverage."""
    
    def __init__(self, rate_limit_delay: float = RATE_LIMIT_DELAY):
        self.rate_limit_delay = rate_limit_delay
        self.last_request_time = {}
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'AI-Lab-Recommendation-System/1.0 (research purposes)',
            'mailto': 'research@university.edu'
        })
        
        self.stats = {
            'semantic_scholar': 0,
            'openalex': 0,
            'crossref': 0,
            'total_attempts': 0,
            'total_success': 0
        }
    
    def _rate_limit(self, api_name: str):
        #  rate limiting per API
        if api_name not in self.last_request_time:
            self.last_request_time[api_name] = 0
        
        elapsed = time.time() - self.last_request_time[api_name]
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self.last_request_time[api_name] = time.time()
    
    def _clean_title(self, title: str) -> str:
        """Clean title for API search."""
        # Remove HTML tags and entities
        title = re.sub(r'<[^>]+>', '', title)
        title = re.sub(r'&[a-z]+;', ' ', title)
        # Remove special Unicode characters
        title = re.sub(r'[^\w\s\-:,.\'\"/()&+α-ωΑ-Ω]', ' ', title)
        # Normalize whitespace
        title = ' '.join(title.split())
        return title.strip()
    
    def _calculate_similarity(self, str1: str, str2: str) -> float:
        """Calculate Jaccard similarity between two strings."""
        set1 = set(str1.lower().split())
        set2 = set(str2.lower().split())
        if not set1 or not set2:
            return 0.0
        intersection = set1 & set2
        union = set1 | set2
        return len(intersection) / len(union)
    
    def search_semantic_scholar(self, title: str, year: Optional[int] = None) -> Optional[Dict]:
        """Search Semantic Scholar API."""
        self._rate_limit('semantic_scholar')
        
        clean_title = self._clean_title(title)
        url = "https://api.semanticscholar.org/graph/v1/paper/search"
        
        params = {
            'query': clean_title,
            'limit': 10,
            'fields': 'title,abstract,year,authors,venue,externalIds,citationCount,publicationDate,url'
        }
        
        if year:
            params['year'] = str(year)
        
        try:
            response = self.session.get(url, params=params, timeout=30)
            if response.status_code == 200:
                data = response.json()
                if data.get('data'):
                    # Try multiple similarity thresholds
                    for threshold in [0.7, 0.6, 0.5]:
                        for paper in data['data']:
                            if self._calculate_similarity(clean_title, paper.get('title', '')) > threshold:
                                if paper.get('abstract'):
                                    self.stats['semantic_scholar'] += 1
                                    return self._format_semantic_scholar(paper)
        except Exception as e:
            logger.debug(f"Semantic Scholar error: {e}")
        
        return None
    
    def search_openalex(self, title: str, year: Optional[int] = None) -> Optional[Dict]:
        """Search OpenAlex API (better coverage, no rate limits)."""
        self._rate_limit('openalex')
        
        clean_title = self._clean_title(title)
        url = "https://api.openalex.org/works"
        
        params = {
            'filter': f'title.search:{clean_title}',
            'per-page': 10
        }
        
        if year:
            params['filter'] += f',publication_year:{year}'
        
        try:
            response = self.session.get(url, params=params, timeout=30)
            if response.status_code == 200:
                data = response.json()
                if data.get('results'):
                    # Try multiple thresholds
                    for threshold in [0.7, 0.6, 0.5, 0.4]:
                        for work in data['results']:
                            work_title = work.get('title', '')
                            if self._calculate_similarity(clean_title, work_title) > threshold:
                                abstract_inverted = work.get('abstract_inverted_index')
                                if abstract_inverted:
                                    abstract = self._reconstruct_abstract(abstract_inverted)
                                    self.stats['openalex'] += 1
                                    return self._format_openalex(work, abstract)
        except Exception as e:
            logger.debug(f"OpenAlex error: {e}")
        
        return None
    
    def search_crossref(self, title: str, year: Optional[int] = None) -> Optional[Dict]:
        """Search Crossref API."""
        self._rate_limit('crossref')
        
        clean_title = self._clean_title(title)
        url = "https://api.crossref.org/works"
        
        params = {
            'query.title': clean_title,
            'rows': 10
        }
        
        try:
            response = self.session.get(url, params=params, timeout=30)
            if response.status_code == 200:
                data = response.json()
                items = data.get('message', {}).get('items', [])
                
                # Try multiple thresholds
                for threshold in [0.7, 0.6, 0.5, 0.4]:
                    for item in items:
                        item_title = ' '.join(item.get('title', []))
                        if self._calculate_similarity(clean_title, item_title) > threshold:
                            abstract = item.get('abstract')
                            if abstract:
                                self.stats['crossref'] += 1
                                return self._format_crossref(item)
        except Exception as e:
            logger.debug(f"Crossref error: {e}")
        
        return None
    
    def _reconstruct_abstract(self, inverted_index: Dict) -> str:
        """Reconstruct abstract from OpenAlex inverted index."""
        if not inverted_index:
            return None
        
        word_positions = []
        for word, positions in inverted_index.items():
            for pos in positions:
                word_positions.append((pos, word))
        
        word_positions.sort(key=lambda x: x[0])
        return ' '.join(word for _, word in word_positions)
    
    def _format_semantic_scholar(self, paper: Dict) -> Dict:
        """Format Semantic Scholar response."""
        return {
            'abstract': paper.get('abstract'),
            'source': 'semantic_scholar',
            'url': paper.get('url'),
            'metadata': {
                'semantic_scholar_id': paper.get('paperId'),
                'doi': paper.get('externalIds', {}).get('DOI'),
                'arxiv_id': paper.get('externalIds', {}).get('ArXiv'),
                'pubmed_id': paper.get('externalIds', {}).get('PubMed'),
                'venue': paper.get('venue'),
                'citation_count': paper.get('citationCount'),
                'publication_date': paper.get('publicationDate'),
                'authors': [a.get('name') for a in paper.get('authors', [])]
            }
        }
    
    def _format_openalex(self, work: Dict, abstract: str) -> Dict:
        # format OpenAlex response
        ids = work.get('ids', {})
        authorships = work.get('authorships', [])
        
        return {
            'abstract': abstract,
            'source': 'openalex',
            'url': ids.get('doi') or work.get('id'),
            'metadata': {
                'openalex_id': work.get('id'),
                'doi': ids.get('doi', '').replace('https://doi.org/', '') if ids.get('doi') else None,
                'arxiv_id': ids.get('arxiv'),
                'pubmed_id': ids.get('pmid', '').replace('https://pubmed.ncbi.nlm.nih.gov/', '') if ids.get('pmid') else None,
                'venue': work.get('primary_location', {}).get('source', {}).get('display_name'),
                'citation_count': work.get('cited_by_count'),
                'publication_date': work.get('publication_date'),
                'authors': [a.get('author', {}).get('display_name') for a in authorships]
            }
        }
    
    def _format_crossref(self, item: Dict) -> Dict:
        """Format Crossref response."""
        return {
            'abstract': item.get('abstract'),
            'source': 'crossref',
            'url': f"https://doi.org/{item.get('DOI')}" if item.get('DOI') else None,
            'metadata': {
                'doi': item.get('DOI'),
                'venue': item.get('container-title', [None])[0],
                'publication_date': self._extract_date(item.get('published', {})),
                'authors': [f"{a.get('given', '')} {a.get('family', '')}".strip() 
                           for a in item.get('author', [])],
                'citation_count': item.get('is-referenced-by-count')
            }
        }
    
    def _extract_date(self, date_parts: Dict) -> Optional[str]:
        """Extract date from Crossref date format."""
        parts = date_parts.get('date-parts', [[]])[0]
        if parts:
            return '-'.join(str(p).zfill(2) for p in parts)
        return None
    
    def retrieve_abstract(self, title: str, year: Optional[int] = None) -> Optional[Dict]:
        """Try multiple APIs in sequence to retrieve abstract."""
        self.stats['total_attempts'] += 1
        
        apis = [
            ('Semantic Scholar', self.search_semantic_scholar),
            ('OpenAlex', self.search_openalex),
            ('Crossref', self.search_crossref)
        ]
        
        for api_name, api_func in apis:
            try:
                result = api_func(title, year)
                if result and result.get('abstract'):
                    self.stats['total_success'] += 1
                    logger.debug(f"  ✓ Found via {api_name}")
                    return result
            except Exception as e:
                logger.debug(f"  Error with {api_name}: {e}")
                continue
        
        return None


class PublicationParser:
    """Parse publications from JSONL structure - Medicine format (flexible parser)."""
    
    @staticmethod
    def parse_publication_line(line: str) -> Optional[Tuple[Optional[int], str, str]]:
        """
        Parse MEDICINE citation formats (flexible):
        1. Authors. Title. Journal (Year).
        2) Authors, Year. Title. Journal.
        3. Authors. Title. Journal, Year.
        """
        # Remove extra whitespace
        line = ' '.join(line.split())
        
        # Remove leading number (1. or 1) etc)
        line = re.sub(r'^\d+[\.)]\s*', '', line)
        
        # Strategy 1: Check for title in quotes
        quoted_match = re.search(r'["""]([^"""]+)["""]', line)
        if quoted_match:
            title = quoted_match.group(1).strip()
            
            # Find year after title (with or without parens)
            after_title = line[quoted_match.end():]
            year_match = re.search(r'\b(\d{4})\b', after_title)
            
            if year_match:
                year = int(year_match.group(1))
                # Journal is between title and year
                journal_text = after_title[:year_match.start()].strip()
                journal = journal_text.strip(',').strip().strip('(').strip()
                
                # Clean up
                title = re.sub(r'[*†‡§¶#%]', '', title).strip()
                journal = re.sub(r'[*†‡§¶#%]', '', journal).strip()
                
                return (year, title, journal)
        
        # Strategy 2: Find year (more permissive but bounded to 1900-2099)
        year = None
        year_match = None
        max_year = datetime.now().year + 1
        for match in re.finditer(r'(19|20)\d{2}', line):
            value = int(match.group(0))
            if not (1900 <= value <= max_year):
                continue
            
            next_char = line[match.end():match.end() + 1]
            if next_char == '-' and line[match.end():match.end() + 8].lower().startswith('-present'):
                continue  # Skip ranges like "2014-present"
            
            year = value
            year_match = match
            break
        
        if year is None:
            return None
        
        before_year = line[:year_match.start()].strip()
        
        # Extract journal and title
        # Journal is usually the last part before year (short, has periods/abbreviations)
        if len(before_year) > 40:
            last_part = before_year[-50:]  # Look at last 50 chars
            
            # Look for journal (capital letter after period)
            journal_matches = list(re.finditer(r'\.\s+([A-Z])', last_part))
            
            if journal_matches:
                # Take the last match as journal start
                last_match = journal_matches[-1]
                journal_start_in_last = last_match.start() + 2
                potential_journal = last_part[journal_start_in_last:].strip()
                
                # Check if it looks like a journal (short, has periods or all caps)
                if len(potential_journal) < 50 and (
                    '.' in potential_journal or 
                    potential_journal.isupper() or
                    re.search(r'[A-Z][a-z]*\.\s+[A-Z]', potential_journal)
                ):
                    journal = potential_journal
                    title_end = len(before_year) - len(last_part) + journal_start_in_last - 2
                    rest = before_year[:title_end].strip()
                else:
                    rest = before_year
                    journal = ""
            else:
                rest = before_year
                journal = ""
        else:
            rest = before_year
            journal = ""
        
        # Extract title (skip authors part if present)
        # Authors typically end with ". " or ".* "
        author_end_patterns = [
            r'\.\*\s+([A-Z])',      # .* Title
            r'\.\s+([A-Z][a-z]+\s[A-Z])',  # . Title Word
            r'[\.\,]\s+([A-Z][a-z]{3,})',   # . Title (word >3 chars)
        ]
        
        rest = rest.strip()
        title = rest
        author_split = re.search(r'^[^.]+\.\s+', rest)
        if author_split:
            title = rest[author_split.end():].strip()
        else:
            for pattern in author_end_patterns:
                match = re.search(pattern, rest)
                if match:
                    title = rest[match.start() + match.group().find(match.group(1)):].strip()
                    break
        
        # If title is still very long (>200 chars), it probably includes authors
        # Try to find first sentence as title
        if len(title) > 200:
            # Look for first real sentence (more than 20 chars before period)
            sentences = re.split(r'\.\s+', rest)
            for sent in sentences:
                if len(sent) > 20 and not re.search(r'^[A-Z][a-z]+,', sent):
                    title = sent
                    break
        
        # Clean up
        title = re.sub(r'[*†‡§¶#%""]', '', title).strip().rstrip('.')
        journal = re.sub(r'[*†‡§¶#%]', '', journal).strip().rstrip('.')
        
        # Handle formats where the year appears before the title "(2018) Title."
        has_parenthetical_year = year_match.start() > 0 and line[year_match.start() - 1] == '('
        if has_parenthetical_year:
            after_year = line[year_match.end():].strip()
            alt_text = after_year.lstrip(').,;:- ')
            if alt_text and alt_text[0].isalpha():
                alt_parts = [p.strip() for p in alt_text.split('.') if p.strip()]
                if alt_parts:
                    alt_title = alt_parts[0]
                    alt_journal = journal
                    if len(alt_parts) > 1:
                        journal_tokens = []
                        for part in alt_parts[1:]:
                            if re.search(r'\d', part):
                                break
                            journal_tokens.append(part)
                        if journal_tokens:
                            alt_journal = ' '.join(journal_tokens)
                    if 10 <= len(alt_title) <= 250:
                        title = alt_title
                        if alt_journal:
                            journal = re.sub(r'[*†‡§¶#%]', '', alt_journal).strip().rstrip('.')
        
        # Sanity check: title should be reasonable length
        if len(title) < 10 or len(title) > 300:
            # Fallback: use everything before year
            title = before_year[:100] if len(before_year) > 100 else before_year
            title = re.sub(r'[*†‡§¶#%""]', '', title).strip()
        
        return (year, title, journal)
    
    @staticmethod
    def extract_publications(before_summary: List[Dict]) -> List[str]:
        """Extract publication lines from before_summary - Medicine format (numbered)."""
        publications = []
        for item in before_summary:
            if item.get('type') == 'publications':
                content = item.get('content')
                
                # Handle None content
                if content is None:
                    logger.debug("  Publications content is None (skipped)")
                    continue
                
                # Clean up the content
                content = content.replace('\r\n', '\n').replace('\r', '\n')
                
                # Medicine format: numbered lines (1. 2. 3. or 1) 2) 3))
                lines = content.split('\n')
                current_pub = ""
                
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    
                    # Check if starts with number (new publication)
                    if re.match(r'^\d+[\.)]\s+', line):
                        # Save previous publication
                        if current_pub:
                            pub = ' '.join(current_pub.split())
                            if len(pub) > 20:  # Relaxed minimum
                                publications.append(pub)
                        # Start new publication
                        current_pub = line
                    else:
                        # Continue current publication
                        current_pub += " " + line
                
                # Don't forget last publication
                if current_pub:
                    pub = ' '.join(current_pub.split())
                    if len(pub) > 20:
                        publications.append(pub)
        
        return publications


def create_google_scholar_url(title: str, year: int) -> str:
    """Generate Google Scholar search URL."""
    import urllib.parse
    query = f"{title} {year}"
    encoded = urllib.parse.quote(query)
    return f"https://scholar.google.com/scholar?q={encoded}"


def process_jsonl_file(input_file: Path, output_professors: Path, output_publications: Path, 
                       rate_limit_delay: float = RATE_LIMIT_DELAY):
    """Process JSONL file and create both professor and publications outputs."""
    
    retriever = MultiAPIRetriever(rate_limit_delay=rate_limit_delay)
    parser = PublicationParser()
    
    total_professors = 0
    total_publications = 0
    all_publications = []  # For flattened publications table
    
    logger.info(f"Starting enhanced retrieval: {input_file}")
    logger.info(f"Professor output: {output_professors}")
    logger.info(f"Publications table: {output_publications}")
    
    with open(input_file, 'r', encoding='utf-8') as infile, \
         open(output_professors, 'w', encoding='utf-8') as prof_out:
        
        for line_num, line in enumerate(infile, 1):
            try:
                data = json.loads(line)
                total_professors += 1
                
                professor_name = data.get('professor_name', 'Unknown')
                university = data.get('university', '')
                department = data.get('department', '')
                
                logger.info(f"\n[{total_professors}] Processing: {professor_name}")
                
                before_summary = data.get('before_summary', [])
                publications_text = parser.extract_publications(before_summary)
                
                if not publications_text:
                    logger.info(f"  No publications found")
                    data['enriched_publications'] = []
                    data['retrieval_metadata'] = {
                        'processed_at': datetime.now().isoformat(),
                        'total_publications': 0,
                        'abstracts_found': 0,
                        'apis_used': ['semantic_scholar', 'openalex', 'crossref'],
                        'note': 'No publications in source data'
                    }
                    prof_out.write(json.dumps(data, ensure_ascii=False) + '\n')
                    continue
                
                logger.info(f"  Found {len(publications_text)} publications")
                total_publications += len(publications_text)
                
                enriched_publications = []
                
                for idx, pub_text in enumerate(publications_text, 1):
                    parsed = parser.parse_publication_line(pub_text)
                    
                    if not parsed:
                        enriched_publications.append({
                            'original_text': pub_text,
                            'parsed': False,
                            'abstract': None,
                            'metadata': None
                        })
                        continue
                    
                    year, title, journal = parsed
                    logger.info(f"  [{idx}/{len(publications_text)}] {title[:60]}...")
                    
                    # Try multi-API retrieval
                    result = retriever.retrieve_abstract(title, year)
                    
                    if result:
                        # Add to enriched publications (for professor file)
                        enriched_pub = { # professor-level data
                            'original_text': pub_text,
                            'parsed': True,
                            'year': year,
                            'title': title,
                            'journal': journal,
                            'abstract': result['abstract'],
                            'source_api': result['source'],
                            'metadata': result['metadata']
                        }
                        enriched_publications.append(enriched_pub)
                        
                        # add to flattened publications table
                        # Convert DOI to direct URL
                        doi = result['metadata'].get('doi')
                        doi_url = f"https://doi.org/{doi}" if doi else None
                        
                        pub_record = {
                            'professor_name': professor_name,
                            'university': university,
                            'department': department,
                            'title': title,
                            'publication_year': year,
                            'journal': journal,
                            'abstract': result['abstract'],
                            'google_scholar_url': create_google_scholar_url(title, year),
                            'doi_url': doi_url,
                            'citation_count': result['metadata'].get('citation_count'),
                            'arxiv_id': result['metadata'].get('arxiv_id'),
                            'pubmed_id': result['metadata'].get('pubmed_id'),
                            'venue': result['metadata'].get('venue'),
                            'authors': result['metadata'].get('authors'),
                            'source_api': result['source'],
                            'retrieved_at': datetime.now().isoformat()
                        }
                        all_publications.append(pub_record)
                        
                        logger.info(f"    ✓ Abstract retrieved ({len(result['abstract'])} chars) via {result['source']}")
                    else:
                        enriched_publications.append({
                            'original_text': pub_text,
                            'parsed': True,
                            'year': year,
                            'title': title,
                            'journal': journal,
                            'abstract': None,
                            'source_api': None,
                            'metadata': None
                        })
                        logger.info(f"    ✗ No abstract found")
                
                # Add enriched data to professor record
                data['enriched_publications'] = enriched_publications
                data['retrieval_metadata'] = {
                    'processed_at': datetime.now().isoformat(),
                    'total_publications': len(publications_text),
                    'abstracts_found': sum(1 for p in enriched_publications if p.get('abstract')),
                    'apis_used': ['semantic_scholar', 'openalex', 'crossref']
                }
                
                prof_out.write(json.dumps(data, ensure_ascii=False) + '\n')
                
                found = sum(1 for p in enriched_publications if p.get('abstract'))
                logger.info(f"  Complete: {found}/{len(enriched_publications)} abstracts retrieved")
                
            except Exception as e:
                logger.error(f"Error on line {line_num}: {e}")
                continue
    
    # Write flattened publications table
    logger.info(f"\nWriting publications table...")
    with open(output_publications, 'w', encoding='utf-8') as pub_out:
        for pub in all_publications:
            pub_out.write(json.dumps(pub, ensure_ascii=False) + '\n')
    
    # Final statistics
    logger.info("\n" + "="*80)
    logger.info("PROCESSING COMPLETE")
    logger.info("="*80)
    logger.info(f"Professors processed: {total_professors}")
    logger.info(f"Total publications: {total_publications}")
    logger.info(f"Abstracts retrieved: {retriever.stats['total_success']}")
    logger.info(f"Publications table records: {len(all_publications)}")
    
    if total_publications > 0:
        success_rate = (retriever.stats['total_success'] / total_publications) * 100
        logger.info(f"Success rate: {success_rate:.2f}%")
    
    logger.info(f"\nAPI Statistics:")
    logger.info(f"  Semantic Scholar: {retriever.stats['semantic_scholar']}")
    logger.info(f"  OpenAlex: {retriever.stats['openalex']}")
    logger.info(f"  Crossref: {retriever.stats['crossref']}")
    logger.info(f"\nOutputs:")
    logger.info(f"  Professors: {output_professors}")
    logger.info(f"  Publications: {output_publications}")
    logger.info("="*80)


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Retrieve abstracts with separate publications table')
    parser.add_argument('input_file', help='Input JSONL file')
    parser.add_argument('output_prefix', help='Output file prefix (will create _professors.jsonl and _publications.jsonl)')
    parser.add_argument('--rate-limit', type=float, default=RATE_LIMIT_DELAY,
                       help=f'Delay between API calls (default: {RATE_LIMIT_DELAY}s)')
    
    args = parser.parse_args()
    
    input_path = Path(args.input_file)
    output_professors = Path(f"{args.output_prefix}_professors.jsonl")
    output_publications = Path(f"{args.output_prefix}_publications.jsonl")
    
    if not input_path.exists():
        logger.error(f"Input file not found: {input_path}")
        return 1
    
    if output_professors.exists() or output_publications.exists():
        response = input(f"Output files exist. Overwrite? (y/n): ")
        if response.lower() != 'y':
            logger.info("Cancelled")
            return 0
    
    try:
        process_jsonl_file(input_path, output_professors, output_publications, args.rate_limit)
        return 0
    except KeyboardInterrupt:
        logger.warning("\nInterrupted by user")
        return 1
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        return 1


if __name__ == '__main__':
    exit(main())

