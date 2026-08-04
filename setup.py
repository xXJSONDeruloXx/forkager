from setuptools import find_packages, setup


setup(
    name="forkager",
    version="0.1.0",
    description="Read-only GitHub fork-network prior-art explorer for humans and AI agents",
    package_dir={"": "src"},
    packages=find_packages("src"),
    entry_points={"console_scripts": ["forkager=forkager.cli:main"]},
    python_requires=">=3.9",
)
