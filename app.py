import os
import requests
import networkx as nx
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network
import tempfile
from typing import Dict, Any, Optional

BASE_URL = "https://api.company-information.service.gov.uk"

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
            st.warning(f"HTTP Error fetching {url}: {e}")
        except requests.exceptions.RequestException as e:
            st.error(f"Request Error fetching {url}: {e}")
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

    def crawl(self, company_number: str, company_name: str, is_target: bool = False, show_officers: bool = False):
        """Recursively crawl the corporate structure."""
        if company_number in self.visited_companies:
            return
        
        self.visited_companies.add(company_number)

        # Target/Core Companies: Deep Blue, Intermediate: Cyan
        node_color = "#1f77b4" if is_target else "#17becf" 
        node_shape = "hexagon" if is_target else "box"
        self.graph.add_node(company_number, label=company_name, color=node_color, node_type="company", title=f"Company: {company_name}\n({company_number})", size=30 if is_target else 25, shape=node_shape)

        if show_officers:
            self.fetch_officers(company_number)
            
        self.fetch_pscs(company_number, show_officers)

    def fetch_officers(self, company_number: str):
        """Fetch officers and add them as nodes/edges."""
        data = self.get_json(f"/company/{company_number}/officers")
        if not data or "items" not in data:
            return
        
        for officer in data["items"]:
            if "resigned_on" in officer:
                continue
            
            name = self._get_name(officer)
            officer_role = officer.get("officer_role", "officer").replace("-", " ").title()
            
            officer_id = officer.get("links", {}).get("officer", {}).get("appointments") or f"officer_{name}_{company_number}"
            
            # Individual Officers: Green
            self.graph.add_node(officer_id, label=name, color="#2ca02c", node_type="officer", title=f"Officer: {name}\nRole: {officer_role}", size=15, shape="dot") 
            self.graph.add_edge(officer_id, company_number, label="Manages", title=f"Manages ({officer_role})", color="#a3a3a3")

    def fetch_pscs(self, company_number: str, show_officers: bool):
        """Fetch Persons with Significant Control (PSCs) and handle recursive corporate entities."""
        data = self.get_json(f"/company/{company_number}/persons-with-significant-control")
        
        # If no items or only ceased items, flag as top-level
        active_pscs = [psc for psc in data.get("items", []) if "ceased_on" not in psc] if data else []
        
        if not active_pscs:
            # Mark the current company node as a Top-Level Corporate Entity (Opaque)
            if company_number in self.graph.nodes:
                attrs = self.graph.nodes[company_number]
                # Only upgrade to Top-Level if it's not the target itself (unless the target has no owners)
                if attrs.get('color') != "#1f77b4":
                    self.graph.nodes[company_number]['color'] = "#800080" # Purple for Top-Level Corporate
                    self.graph.nodes[company_number]['title'] = attrs.get('title', '') + "\n(Top-Level Entity - No Active PSCs)"
            return
        
        for psc in active_pscs:
            name = self._get_name(psc)
            kind = psc.get("kind", "")
            natures_of_control = psc.get("natures_of_control", [])
            control_labels = [clean_slug(n) for n in natures_of_control]
            hover_text = "Controls:\n" + "\n".join(control_labels) if control_labels else "Controls"

            is_corporate = "corporate" in kind or "legal-person" in kind

            if is_corporate:
                registration_number = psc.get("identification", {}).get("registration_number")
                if not registration_number:
                    # Fallback: attempt to search for the parent company by name
                    target = self.search_company(name)
                    if target:
                        registration_number = target.get("company_number")

                if registration_number:
                    self.crawl(registration_number, name, is_target=False, show_officers=show_officers)
                    self.graph.add_edge(registration_number, company_number, label="Controls", title=hover_text, color="#8b0000")
                else:
                    node_id = f"corp_psc_{name}_{company_number}"
                    self.graph.add_node(node_id, label=name, color="#800080", node_type="company", title=f"Corporate PSC: {name}\n(Unresolved ID - Assumed Top-Level)", size=25, shape="box") 
                    self.graph.add_edge(node_id, company_number, label="Controls", title=hover_text, color="#8b0000")
            else:
                node_id = psc.get("links", {}).get("self") or f"psc_{name}_{company_number}"
                # Ultimate Beneficial Owners (Individual PSCs): Gold Star
                self.graph.add_node(node_id, label=name, color="#ffcc00", node_type="psc", title=f"Ultimate Beneficial Owner: {name}", size=35, shape="star") 
                self.graph.add_edge(node_id, company_number, label="Controls", title=hover_text, color="#8b0000")

    def draw_interactive(self, layout_style="Hierarchical Tree (Top-Down)"):
        """Generate an interactive HTML graph using Pyvis."""
        if self.graph.number_of_nodes() == 0:
            return None

        # Create a Pyvis network with physics enabled
        net = Network(height='700px', width='100%', bgcolor='#ffffff', font_color='black', directed=True)
        
        if "Hierarchical" in layout_style:
            # UD = Up-Down (Parents at top). DU = Down-Up (Parents at bottom).
            direction = "UD" if "Top-Down" in layout_style else "DU"
            net.set_options(f"""
            var options = {{
              "layout": {{
                "hierarchical": {{
                  "enabled": true,
                  "direction": "{direction}",
                  "sortMethod": "directed",
                  "nodeSpacing": 200,
                  "levelSeparation": 200
                }}
              }},
              "physics": {{
                "hierarchicalRepulsion": {{
                  "centralGravity": 0.0,
                  "springLength": 150,
                  "springConstant": 0.01,
                  "nodeDistance": 200,
                  "damping": 0.09
                }},
                "solver": "hierarchicalRepulsion"
              }}
            }}
            """)
        else:
            net.barnes_hut(gravity=-8000, central_gravity=0.3, spring_length=200, spring_strength=0.04, damping=0.09)

        
        # We manually load nodes and edges to ensure formatting carries over cleanly to Pyvis
        for node_id, data in self.graph.nodes(data=True):
            net.add_node(
                node_id, 
                label=data.get('label', ''), 
                title=data.get('title', ''), 
                color=data.get('color', '#cccccc'), 
                size=data.get('size', 15),
                shape=data.get('shape', 'dot')
            )

        for source, target, data in self.graph.edges(data=True):
            net.add_edge(
                source, 
                target, 
                label=data.get('label', ''), 
                title=data.get('title', ''), 
                color=data.get('color', '#cccccc'),
                width=2
            )

        # Save to temporary file and read HTML
        with tempfile.NamedTemporaryFile(delete=False, suffix='.html') as f:
            tmp_path = f.name
        
        net.save_graph(tmp_path)
        
        with open(tmp_path, 'r', encoding='utf-8') as f:
            html_string = f.read()
            
        os.remove(tmp_path)
        return html_string


def main():
    st.set_page_config(page_title="UK Company Ownership Mapper", layout="wide", page_icon="🏢")
    
    st.title("🏢 UK Company Ownership Mapper")
    st.markdown("Enter a company name or company number to fetch and map out its ownership structure interactively.")
    
    with st.sidebar:
        st.header("Settings")
        api_key = st.text_input("Companies House API Key", value=os.environ.get("COMPANIES_HOUSE_API_KEY", ""), type="password")
        st.markdown("[Get an API Key here](https://developer.company-information.service.gov.uk/)")
        
        st.markdown("---")
        st.subheader("Visualization Options")
        show_officers = st.checkbox("Include Directors/Officers", value=False, help="Uncheck to hide managing directors and focus purely on the ascending ownership structure (PSCs/UBOs).")
        layout_style = st.radio("Layout Style", ["Hierarchical Tree (Top-Down)", "Hierarchical Tree (Bottom-Up)", "Physics-based Web"], index=0, help="Hierarchical cleanly structures from Subsidiary to UBO.")

        st.markdown("---")
        st.markdown("### Graph Legend")
        st.markdown(
            """
            - <span style='color:#1f77b4; font-size: 20px;'>⬢</span> **Target Company** (Hexagon)
            - <span style='color:#17becf; font-size: 20px;'>■</span> **Holding / Parent Co.** (Cyan Box)
            - <span style='color:#800080; font-size: 20px;'>■</span> **Top-Level Corporate Entity** (Purple Box) - *No Active PSCs declared*
            - <span style='color:#2ca02c; font-size: 20px;'>●</span> **Individual Officer** (Dot)
            - <span style='color:#ffcc00; font-size: 24px;'>★</span> **Ultimate Beneficial Owner** (Gold Star)
            """, unsafe_allow_html=True
        )
        st.markdown("*Hint: You can drag nodes, zoom in/out, and hover over nodes/edges for more details.*")

    query = st.text_input("Enter Company Name or Number:", placeholder="e.g. Monzo Bank Limited")
    
    if st.button("Generate Interactive Map", type="primary"):
        if not api_key:
            st.error("Please enter a Companies House API Key in the sidebar.")
        elif not query:
            st.warning("Please enter a company name or number to search.")
        else:
            with st.spinner(f"Crawling corporate structure for '{query}'..."):
                builder = CompanyGraphBuilder(api_key)
                target = builder.search_company(query)
                
                if not target:
                    st.error(f"No company found for query '{query}' or an API error occurred.")
                else:
                    company_number = target["company_number"]
                    title = target["title"]
                    st.success(f"Found Company: **{title}** ({company_number})")
                    
                    builder.crawl(company_number, title, is_target=True, show_officers=show_officers)
                    
                    st.info(f"Generated a graph with **{builder.graph.number_of_nodes()}** entities and **{builder.graph.number_of_edges()}** relationships.")
                    
                    html_graph = builder.draw_interactive(layout_style=layout_style)
                    
                    if html_graph:
                        # Render the interactive pyvis graph in Streamlit
                        components.html(html_graph, height=750, scrolling=True)
                    else:
                        st.warning("Graph is empty. No relationships found.")

if __name__ == "__main__":
    main()
