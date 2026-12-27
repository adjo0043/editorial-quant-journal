export const SITE_CONFIG = {
  title: "Alex Djousse",
  description:
    "Work by Alex Djousse in actuarial science, option pricing and numerical methods, with the code behind it.",
  tagline: "Mortality, option pricing and numerical methods.",
  author: {
    name: "Alex Djousse",
    role: "M.Sc. student in Actuarial Science",
    affiliation: "Université libre de Bruxelles (ULB)",
    intro:
      "I build quantitative models in R, Python and C++, from raw data to a price or a risk measure. Each entry below summarises one project and links to its code.",
    about:
      "I work on mortality, option pricing and numerical methods, mostly in R, Python and C++. My interests are risk modelling, applied statistics and decisions based on data.",
    education: [
      { degree: "M.Sc. in Actuarial Science", school: "Université libre de Bruxelles (ULB)", note: "In progress" },
      { degree: "B.Sc. in Mathematics", school: "University of Namur", note: "Completed" },
    ],
    focus: [
      "Mortality: life tables, Lee–Carter models and annuity pricing",
      "Option pricing: closed formulas, binomial trees and Monte Carlo",
      "Numerical methods: linear solvers, differential equations and optimisation",
      "Bayesian calibration of epidemic models",
    ],
    inProgress:
      "Motor third-party liability pricing in Python. Claim frequency and severity models are combined into a pure premium. This is a pair project, private for now.",
    tools: [
      { label: "Statistics", items: "R, Python (NumPy, SciPy, pandas)" },
      { label: "Fast numerical code", items: "C++17 (CMake, Eigen, OpenMP, GoogleTest)" },
      { label: "Numerical methods", items: "MATLAB, Julia" },
      { label: "Writing and versioning", items: "LaTeX, Git" },
    ],
    github: "https://github.com/adjo0043",
    linkedin: "https://www.linkedin.com/in/alex-djousse-ba6653232",
    email: "alextedongmene@gmail.com",
  },
  nav: [
    { label: "Work", href: "/" },
    { label: "About", href: "/about" },
    { label: "RSS", href: "/rss" },
  ],
};
