from glob import glob
from setuptools import find_packages, setup

package_name = "shield_vio_gazebo"
setup(
    name=package_name,
    version="0.3.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.launch.py")),
        ("share/" + package_name + "/config", glob("config/*.yaml")),
        ("share/" + package_name + "/config/scenarios", glob("config/scenarios/*.yaml")),
        ("share/" + package_name + "/worlds", glob("worlds/*.sdf")),
    ],
    install_requires=["setuptools", "numpy"],
    extras_require={"test": ["pytest"]}, zip_safe=True,
    maintainer="Panagiota Grosdouli",
    maintainer_email="75089541+panagiotagrosdouli@users.noreply.github.com",
    description="Gazebo Harmonic mobile robot bridge and seeded sensor degradation node.",
    license="MIT",
    entry_points={"console_scripts": ["sensor_degradation = shield_vio_gazebo.degradation_node:main"]},
)
