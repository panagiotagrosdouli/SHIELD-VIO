from glob import glob
from setuptools import setup
package_name = 'shield_vio_bringup'
setup(name=package_name, version='0.3.0', packages=[], data_files=[
    ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
    ('share/' + package_name, ['package.xml']),
    ('share/' + package_name + '/config', glob('config/*.yaml')),
    ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
], install_requires=['setuptools'], extras_require={"test": ["pytest"]}, zip_safe=True,
    maintainer='Panagiota Grosdouli', maintainer_email='75089541+panagiotagrosdouli@users.noreply.github.com',
    description='SHIELD-VIO integrated bringup', license='MIT')
