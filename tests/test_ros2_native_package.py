from pathlib import Path
import xml.etree.ElementTree as ET


def test_native_manifest_matches_existing_python_package():
    root = ET.parse("package.xml").getroot()
    assert root.findtext("name") == "shield_vio"
    assert root.findtext("export/build_type") == "ament_cmake"
    cmake = Path("CMakeLists.txt").read_text()
    assert "ament_python_install_package(shield_vio)" in cmake
    assert "ament_python_install_package(scripts)" in cmake
    assert Path("ros2_package/launch/simulation.launch.py").is_file()
    assert Path("ros2_package/entrypoint.py").is_file()
