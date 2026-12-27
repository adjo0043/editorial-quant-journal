export interface NavItem {
  label: string;
  href: string;
}

export interface SiteConfig {
  title: string;
  description: string;
  siteUrl: string;
  author: {
    name: string;
    role: string;
    affiliation: string;
    location: string;
    bioLines: [string, string, string];
    aboutParagraphs: string[];
    researchFocus: string[];
    links: {
      github: string;
      linkedin: string;
      email: string;
    };
  };
  nav: NavItem[];
}

export const SITE_CONFIG: SiteConfig = {
  title: "Notes on Stochastic Numerics",
  description:
    "A technical portfolio and quantitative project journal covering stochastic differential equations, numerical optimization, and statistical computing.",
  siteUrl: "https://quant-journal.example.com",
  author: {
    name: "Elena Vance",
    role: "Quantitative Researcher & Scientific Software Engineer",
    affiliation: "Independent Research Practice",
    location: "Zurich, Switzerland",
    bioLines: [
      "Quantitative researcher working on stochastic numerical methods, variance reduction, and high-performance scientific computing.",
      "This journal archives technical notes, empirical benchmarks, and reproducible derivations exported from Jupyter notebooks and LaTeX reports.",
      "All mathematical expressions are typeset at build time with strict validation and zero client-side rendering overhead.",
    ],
    aboutParagraphs: [
      "I study discretization error, Monte Carlo variance reduction, and convex optimization algorithms for stochastic dynamical systems. Most entries in this journal begin as working LaTeX derivations or Jupyter experiments before being edited into self-contained technical monographs.",
      "My engineering work focuses on deterministic numerical pipelines in C++ and Python, emphasizing reproducible benchmarks, strict error tolerances, and transparent statistical reporting over informal claims.",
    ],
    researchFocus: [
      "Strong and weak convergence of stochastic differential equation integrators",
      "Multilevel Monte Carlo and control variate variance-reduction schemes",
      "First-order stochastic approximation and adaptive step-size schedules",
      "Reproducible numerical workflows bridging C++, Python, and static publishing",
    ],
    links: {
      github: "https://github.com/elena-vance-quant",
      linkedin: "https://www.linkedin.com/in/elena-vance-quant",
      email: "mailto:elena.vance@quant-journal.example.com",
    },
  },
  nav: [
    { label: "Journal", href: "/" },
    { label: "About", href: "/about" },
    { label: "RSS", href: "/rss.xml" },
  ],
};
