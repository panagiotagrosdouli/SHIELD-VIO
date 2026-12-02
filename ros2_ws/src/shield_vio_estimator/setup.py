from glob import glob
from setuptools import find_packages, setup

package_name = "shield_vio_estimator"

setup(
    name=package_name,
    version="0.3.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.launch.py")),
        ("share/" + package_name + "/config", glob("config/*.yaml")),
    ],
    install_requires=["setuptools", "numpy"],
    extras_require={"test": ["pytest"]}, zip_safe=True,
    maintainer="Panagiota Grosdouli",
    maintainer_email="75089541+panagiotagrosdouli@users.noreply.github.com",
    description="Stereo and inertial ESKF estimator lifecycle node.",
    license="MIT",
    entry_points={"console_scripts": ["stereo_eskf = shield_vio_estimator.node:main"]},
)
