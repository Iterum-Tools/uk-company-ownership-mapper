import os
import sys
import getpass
import requests
import networkx as nx
import matplotlib.pyplot as plt
from typing import Dict, Any, Optional

BASE_URL = "https://api.company-information.service.gov.uk"

def get_api_key() -> str:
    """Fetch the API key from environment variable or prompt the user."""
    api_key = os.environ.get("COMPANIES_HOUSE_API_KEY")
    if not api_key:
        print("COMPANIES_HOUSE_API_KEY environment variable not found.")
        api_key = getpass.getpass("Enter your Companies House API Key: ")
        if not api_key:
            print("API Key is required.")
            sys.exit(1)
    return api_key

def clean_slug(slug: str) -> str:
    """Clean the nature of control slug into a readable title."""
    if not slug:
        return ""
    return slug.replace("-", " ").title()

class CompanyGraphBuilder:
    def __init__(self, api_key: str):
        self.session = requests.Session()
        # Basic Auth: API key is the username, password is blank
        self.session.auth = (api_key, "")
        self.graph = nx.DiGraph()
        self.visited_companies = set()

    def get_json(self, endpoint: str) -> Optional[Dict[str, Any]]:
        """Helper to fetch JSON from the API."""
        url = f"{BASE_URL}{endpoint}"
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if response.status_code == 404:
                return None
            print(f"HTTP Error fetching {url}: {e}")
        except requests.exceptions.RequestException as e:
            print(f"Request Error fetching {url}: {e}")
        return None

    def search_company(self, query: str) -> Optional[Dict[str, str]]:
        """Search for a company by query string and return the top match."""
        data = self.get_json(f"/search/companies?q={query}")
        if data and "items" in data and len(data["items"]) > 0:
            top_match = data["items"][0]
            return {
                "company_number": top_match.get("company_number"),
                "title": top_match.get("title")
            }
        return None

    def _get_name(self, item: Dict[str, Any]) -> str:
        """Robustly extract a name from either 'name' or 'name_elements'."""
        name = item.get("name")
        if name:
            return name
        name_elements = item.get("name_elements", {})
        if name_elements:
            parts = [
                name_elements.get("title", ""),
                name_elements.get("forename", ""),
                name_elements.get("middle_name", ""),
                name_elements.get("surname", "")
            ]
            return " ".join(p for p in parts if p).strip()
        return "Unknown"

    def crawl(self, company_number: str, company_name: str, is_target: bool = False):
        """Recursively crawl the corporate structure."""
        if company_number in self.visited_companies:
            return
        
        self.visited_companies.add(company_number)

        # Add the company node
        # Target/Core Companies: Deep Blue, Intermediate: Cyan
        node_color = "#1f77b4" if is_target else "#17becf" 
        self.graph.add_node(company_number, label=company_name, color=node_color, node_type="company")

        self.fetch_officers(company_number)
        self.fetch_pscs(company_number)

    def fetch_officers(self, company_number: str):
        """Fetch officers and add them as nodes/edges."""
        data = self.get_json(f"/company/{company_number}/officers")
        if not data or "items" not in data:
            return
        
        for officer in data["items"]:
            # Filter out resigned officers
            if "resigned_on" in officer:
                continue
            
            name = self._get_name(officer)
            officer_role = officer.get("officer_role", "officer").replace("-", " ").title()
            
            officer_id = officer.get("links", {}).get("officer", {}).get("appointments") or f"officer_{name}_{company_number}"
            
            # Individual Officers: Green
            self.graph.add_node(officer_id, label=name, color="#2ca02c", node_type="officer") 
            # Directed edge from Officer -> Company
            self.graph.add_edge(officer_id, company_number, label=f"Manages\n({officer_role})")

    def fetch_pscs(self, company_number: str):
        """Fetch Persons with Significant Control (PSCs) and handle recursive corporate entities."""
        data = self.get_json(f"/company/{company_number}/persons-with-significant-control")
        if not data or "items" not in data:
            return
        
        for psc in data["items"]:
            # Filter out ceased PSCs (similar conceptually to resigned officers)
            if "ceased_on" in psc:
                continue
            
            name = self._get_name(psc)
            kind = psc.get("kind", "")
            natures_of_control = psc.get("natures_of_control", [])
            control_labels = [clean_slug(n) for n in natures_of_control]
            edge_label = "Controls\n" + "\n".join(control_labels) if control_labels else "Controls"

            # Check if PSC is a corporate entity
            is_corporate = "corporate" in kind or "legal-person" in kind

            if is_corporate:
                registration_number = psc.get("identification", {}).get("registration_number")
                if registration_number:
                    # Recursive crawl for the corporate owner
                    self.crawl(registration_number, name, is_target=False)
                    # Directed edge from Corporate Owner -> Company
                    self.graph.add_edge(registration_number, company_number, label=edge_label)
                else:
                    node_id = f"corp_psc_{name}_{company_number}"
                    # Intermediate Corporate Owners: Cyan
                    self.graph.add_node(node_id, label=name, color="#17becf", node_type="company") 
                    self.graph.add_edge(node_id, company_number, label=edge_label)
            else:
                node_id = psc.get("links", {}).get("self") or f"psc_{name}_{company_number}"
                # Individual Beneficial Owners (PSCs): Red
                self.graph.add_node(node_id, label=name, color="#d62728", node_type="psc") 
                self.graph.add_edge(node_id, company_number, label=edge_label)

    def draw(self):
        """Draw the graph using NetworkX and Matplotlib."""
        if self.graph.number_of_nodes() == 0:
            print("Graph is empty. Nothing to draw.")
            return

        plt.figure(figsize=(16, 12))
        
        # Spring layout with sufficient spacing (k)
        pos = nx.spring_layout(self.graph, k=2.5, iterations=50)

        colors = [self.graph.nodes[n].get("color", "#cccccc") for n in self.graph.nodes]
        labels = {n: self.graph.nodes[n].get("label", str(n)) for n in self.graph.nodes}
        edge_labels = {(u, v): d.get("label", "") for u, v, d in self.graph.edges(data=True)}

        # Draw nodes with distinct colors
        nx.draw_networkx_nodes(
            self.graph, pos, 
            node_color=colors, 
            node_size=3000, 
            alpha=0.9, 
            edgecolors="white"
        )
        
        # Draw edges
        nx.draw_networkx_edges(
            self.graph, pos, 
            edge_color="gray", 
            arrows=True, 
            arrowsize=20, 
            min_source_margin=25, 
            min_target_margin=25
        )
        
        # Draw node labels
        nx.draw_networkx_labels(
            self.graph, pos, 
            labels=labels, 
            font_size=8, 
            font_family="sans-serif", 
            font_weight="bold"
        )
        
        # Draw edge labels
        nx.draw_networkx_edge_labels(
            self.graph, pos, 
            edge_labels=edge_labels, 
            font_size=6, 
            label_pos=0.5,
            bbox=dict(facecolor='white', alpha=0.7, edgecolor='none', pad=0.5)
        )

        plt.title("UK Company Ownership Structure", fontsize=18, fontweight="bold", pad=20)
        
        # Create custom legend
        from matplotlib.lines import Line2D
        legend_elements = [
            Line2D([0], [0], marker='o', color='w', label='Target Company', markerfacecolor='#1f77b4', markersize=12),
            Line2D([0], [0], marker='o', color='w', label='Intermediate/Holding Co', markerfacecolor='#17becf', markersize=12),
            Line2D([0], [0], marker='o', color='w', label='Individual Officer', markerfacecolor='#2ca02c', markersize=12),
            Line2D([0], [0], marker='o', color='w', label='Individual PSC', markerfacecolor='#d62728', markersize=12)
        ]
        plt.legend(handles=legend_elements, loc='upper left', frameon=True)
        
        plt.axis("off")
        plt.tight_layout()
        plt.show()

def main():
    print("===========================================")
    print("   UK Company Ownership Structure Mapper   ")
    print("===========================================")
    
    try:
        query = input("\nEnter a company name or number to search: ").strip()
    except EOFError:
        print("\nInput stream closed. Exiting.")
        return
    except KeyboardInterrupt:
        print("\nExiting.")
        return
    
    if not query:
        print("Query cannot be empty.")
        return

    api_key = get_api_key()
    builder = CompanyGraphBuilder(api_key)

    print(f"\nSearching for '{query}'...")
    target = builder.search_company(query)
    if not target:
        print("No companies found or API error occurred.")
        return
    
    company_number = target["company_number"]
    title = target["title"]
    print(f"Match found: {title} (Company Number: {company_number})")
    print("\nCrawling relationships... This might take a moment depending on the complexity of the structure.")

    builder.crawl(company_number, title, is_target=True)

    print(f"\nGraph successfully built!")
    print(f"Total Nodes: {builder.graph.number_of_nodes()}")
    print(f"Total Edges: {builder.graph.number_of_edges()}")
    
    print("\nGenerating visualization...")
    builder.draw()

if __name__ == "__main__":
    main()
