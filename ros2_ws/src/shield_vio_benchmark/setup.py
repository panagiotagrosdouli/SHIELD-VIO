from setuptools import setup
package_name = 'shield_vio_benchmark'
setup(name=package_name, version='0.3.0', data_files=[
    ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
    ('share/' + package_name, ['package.xml']),
], packages=['shield_vio_benchmark'], install_requires=['setuptools'], extras_require={"test": ["pytest"]}, zip_safe=True,
    maintainer='Panagiota Grosdouli', maintainer_email='75089541+panagiotagrosdouli@users.noreply.github.com',
    description='SHIELD-VIO integration benchmark tools', license='MIT',
    entry_points={'console_scripts': [
        'check_stack_topics = shield_vio_benchmark.check_stack_topics:main',
        'check_estimator_runtime = shield_vio_benchmark.check_estimator_runtime:main',
        'fetch_dataset_asset = shield_vio_benchmark.fetch_dataset_asset:main',
    ]})
