from setuptools import setup, find_packages

setup(
    name="puzzle-book-factory",
    version="1.0.0",
    description="Automated pipeline for generating KDP-compliant puzzle books at scale",
    author="Puzzle Book Factory",
    python_requires=">=3.10",
    packages=find_packages(),
    install_requires=[
        "reportlab>=4.0.0",
        "Pillow>=10.0.0",
        "click>=8.1.0",
        "PyYAML>=6.0.0",
        "requests>=2.31.0",
        "python-dotenv>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
            "puzzle-book=src.cli:cli",
        ],
    },
)
