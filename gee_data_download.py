# 这是一个示例 Python 脚本。

# 按 Shift+F10 执行或将其替换为您的代码。
# 按 双击 Shift 在所有地方搜索类、文件、工具窗口、操作和设置。


def print_hi(name):
    # 在下面的代码行中使用断点来调试脚本。
    print(f'Hi, {name}')  # 按 Ctrl+F8 切换断点。


# 按装订区域中的绿色按钮以运行脚本。
if __name__ == '__main__':
    print_hi('PyCharm')

# 访问 https://www.jetbrains.com/help/pycharm/ 获取 PyCharm 帮助

import ee
import geemap
import os
ee.Authenticate(force=True)

geemap.set_proxy(7897)
ee.Initialize()
Map = geemap.Map()
Map

import datetime

#定义长沙市的经纬度边界
changsha_bbox = ee.Geometry.Rectangle([
    111.8, #西经度
    27.5, #南纬度
    114.2, #东经度
    29.0 #北纬度
])

#可视化区域
Map = geemap.Map()
Map.addLayer(changsha_bbox, {'color': 'red', 'fillColor': '00000000'}, 'Changsha Administrative Region')
Map.centerObject(changsha_bbox, 8)
Map

#定义时间范围
start_date = '2024-07-06'
end_date = '2024-08-31'

#获取Landsat8数据
def get_landsat8_data(start_date, end_date, region):
    collection = ee.ImageCollection('LANDSAT/LC08/C02/T1_L2')\
    .filterDate(start_date, end_date)\
    .filterBounds(region)\
    .filter(ee.Filter.lt('CLOUD_COVER', 20)) #筛选云量低于20%的数据

    return collection

#landsat 8 Collection 2 Level 2数据集不需要再进行大气校正和辐射定标，因为这些处理已经由USGS（美国地质调查局）完成了

# 计算水体指数
def calculate_water_indices(image):
    # NDWI（归一化水体指数）
    ndwi = image.normalizedDifference(['SR_B3', 'SR_B5']).rename('NDWI')

    # MNDWI（改进的归一化水体指数，更好）
    mndwi = image.normalizedDifference(['SR_B3', 'SR_B6']).rename('MNDWI')

    # AWEI（自动水体提取指数）
    awei = image.expression(
        'Blue + 2.5*Green - 1.5*(NIR + SWIR1) - 0.25*SWIR2', {
            'Blue': image.select('SR_B2'),
            'Green': image.select('SR_B3'),
            'NIR': image.select('SR_B5'),
            'SWIR1': image.select('SR_B6'),
            'SWIR2': image.select('SR_B7')
        }).rename('AWEI')

    return image.addBands(ndwi).addBands(mndwi).addBands(awei)


# 提取水体
def extract_water(image):
    # 使用MNDWI进行水体提取（效果通常最好）
    mndwi = image.select('MNDWI')

    # 阈值法进行水体提取（MNDWI > 0，通常是水体）
    water = mndwi.gt(0).rename('water')

    # 可选择使用OTSU算法自动确定阈值
    # 首先需要计算直方图，这里简化使用固定阈值

    return image.addBands(water)


# 主程序
def main():
    # 获取数据
    landsat8_collection = get_landsat8_data(start_date, end_date, changsha_bbox)

    # 检查数据的可获得性
    image_count = landsat8_collection.size().getInfo()
    print(f"找到{image_count}符合条件的影像")

    if image_count == 0:
        print("尝试扩展时间范围……")
        landsat8_collection = get_landsat8_data('2024-06-01', '2024-09-30', changsha_bbox)
        image_count = landsat8_collection.size().getInfo()
        print(f"扩展时间范围后找到{image_count}景影像")

    if image_count > 0:
        # 选择云量最小的影像
        least_cloudy = landsat8_collection.sort('CLOUD_COVER').first()

        # 计算水体指数
        image_with_indices = calculate_water_indices(least_cloudy)

        # 提取水体
        water_image = extract_water(image_with_indices)

        # 可视化
        Map = geemap.Map()
        Map.centerObject(changsha_bbox, 9)

        # 原始影像
        vis_params = {
            'bands': ['SR_B4', 'SR_B3', 'SR_B2'],
            'min': 0,
            'max': 30000,
            'gamma': 1.4
        }
        Map.addLayer(least_cloudy, vis_params, '原始影像')

        # 水体指数
        mndwi_params = {'min': -1, 'max': 1, 'palette': ['blue', 'white', 'green']}
        Map.addLayer(image_with_indices.select('MNDWI'), mndwi_params, 'MNDWI指数')

        # 提取的水体
        water_params = {'min': 0, 'max': 1, 'palette': ['black', 'blue']}
        Map.addLayer(water_image.select('water'), water_params, '提取的水体')

        Map.addLayer(changsha_bbox, {'color': 'red'}, '研究区域')
        Map

        # 导出结果
        export_water_data(water_image, least_cloudy, landsat8_collection)

        return water_image, least_cloudy, landsat8_collection

    else:
        print("没有找到可用的影像数据")
        return None, None, None


# 导出水体数据
def export_water_data(water_image, original, collection):
    # 获取当前时间戳
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    # 导出水体掩膜
    water_mask = water_image.select('water')

    task = ee.batch.Export.image.toDrive(
        image=water_mask,
        description=f'Water_Mask_Changsha_{timestamp}',
        folder='GEE_Water_Extraction',
        fileNamePrefix=f'water_mask_changsha_{timestamp}',
        scale=30,
        region=changsha_bbox,
        maxPixels=1e13,
        fileFormat='GeoTIFF'
    )
    task.start()
    print("水体掩膜导出任务已开始")

    # 导出单景影像的MNDWI指数
    mndwi_single = water_image.select('MNDWI')
    task2 = ee.batch.Export.image.toDrive(
        image=mndwi_single,
        description=f'MNDWI_Single_Changsha_{timestamp}',
        folder='GEE_Water_Extraction',
        fileNamePrefix=f'mndwi_single_changsha_{timestamp}',
        scale=30,
        region=changsha_bbox,
        maxPixels=1e13,
        fileFormat='GeoTIFF'
    )
    task2.start()
    print("单景影像MNDWI指数导出任务已开始")

    # 导出多时相MNDWI指数（中值合成）
    mndwi_collection = collection.map(calculate_water_indices).select('MNDWI')
    mndwi_median = mndwi_collection.median()

    task3 = ee.batch.Export.image.toDrive(
        image=mndwi_median,
        description=f'MNDWI_Median_Changsha_{timestamp}',
        folder='GEE_Water_Extraction',
        fileNamePrefix=f'mndwi_median_changsha_{timestamp}',
        scale=30,
        region=changsha_bbox,
        maxPixels=1e13,
        fileFormat='GeoTIFF'
    )
    task3.start()
    print("多时相MNDWI指数中值合成导出任务已开始")

    # 创建一个函数来导出每个时间点的MNDWI
    def export_time_series_mndwi(img):
        date = ee.Date(img.get('DATE_ACQUIRED')).format('YYYYMMdd').getInfo()
        mndwi_img = calculate_water_indices(img).select('MNDWI')

        task = ee.batch.Export.image.toDrive(
            image=mndwi_img,
            description=f'MNDWI_{date}_Changsha',
            folder='GEE_Water_Extraction_TimeSeries',
            fileNamePrefix=f'mndwi_changsha_{date}',
            scale=30,
            region=changsha_bbox,
            maxPixels=1e13,
            fileFormat='GeoTIFF'
        )
        task.start()
        return task

    # 对于大量的影像，只导出前面几个即可，避免任务过多
    if collection.size().getInfo() > 5:
        print("影像数量较多，只导出前5个时间点的MNDWI指数")
        limited_collection = collection.limit(5)
    else:
        limited_collection = collection

    # 导出时间序列
    time_series_tasks = []
    for i in range(limited_collection.size().getInfo()):
        img = ee.Image(limited_collection.toList(limited_collection.size()).get(i))
        task = export_time_series_mndwi(img)
        time_series_tasks.append(task)
        print(f"时间序列MNDWI指数导出任务{i + 1}已开始")

    return task, task2, task3, time_series_tasks

#运行主程序
water_result, original_image, collection = main()

# 检查任务状态
import time


def check_task_status(tasks_list=None):
    """
    检查任务状态的函数

    参数：
    tasks_list：可选的任务列表，如果提供则只检查这些任务
    """

    if tasks_list is None:
        # 如果没有给定的任务列表，则检查所有任务
        tasks = ee.batch.Task.list()
        print("所有任务列表：")
    else:
        # 检查提供的任务列表
        tasks = tasks_list
        print("指定任务列表：")

    completed_count = 0
    failed_count = 0
    running_count = 0
    unknown_count = 0

    for task in tasks:
        status = task.status()
        state = status['state']
        task_id = task.id

        print(f"任务ID：{task_id}，状态：{state}")

        if state == 'COMPLETED':
            print(f"任务{task_id}已完成！")
            completed_count += 1
        elif state == 'FAILED':
            error_msg = status.get('error_message', '未知错误')
            print(f"任务{task_id}失败，错误信息：{error_msg}")
            failed_count += 1
        elif state == 'RUNNING':
            print(f"任务{task_id}正在运行……")
            running_count += 1
        elif state == 'READY':
            print(f"任务{task_id}准备就绪，等待执行")
            running_count += 1
        else:
            print(f"任务{task_id}状态未知：{state}")
            unknown_count += 1

    print(f"\n任务统计：已完成{completed_count}，失败{failed_count}，运行中{running_count}，未知{unknown_count}")

    return completed_count, failed_count, running_count, unknown_count


# 检查所有任务
print("=" * 50)
print("检查所有任务状态：")
completed, failed, running, unknown = check_task_status()


# 如果需要持续监控任务状态，可以使用以下代码（非必需步骤，仅作为补充内容，选择性使用）
def monitor_tasks(interval_minutes=5, max_checks=12):
    """
    持续监控任务状态的函数

    参数：
    interval_minutes：检查间隔（分钟）
    max_checks：最大检查次数
    """
    print(f"\n开始监控任务，每{interval_minutes}分钟检查一次，最多检查{max_checks}次")

    for i in range(max_checks):
        print(f"\n第{i + 1}次检查({datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
        completed, failed, running, unknown = check_task_status()

        if running == 0 and unknown == 0:
            print("所有任务已完成或失败，终止监控")
            break

        if i < max_checks - 1:  # 最后一次不需要等待
            print(f"等待{interval_minutes}分钟后再次检查……")
            time.sleep(interval_minutes * 60)
    print("任务结束")


# 启动监控任务
monitor_tasks(interval_minutes=5, max_checks=12)


# 如果要检查特定类型的任务，可以使用过滤功能（非必需步骤，仅作为补充内容，选择性使用）
def check_task_by_description(keyword):
    """
    根据描述关键字检查特定任务

    参数：
    keywords：任务描述中的关键字
    """
    all_tasks = ee.batch.Task.list()
    filtered_tasks = []

    for task in all_tasks:
        status = task.status()
        description = status.get('description', '')
        if keyword.lower() in description.lower():
            filtered_tasks.append(task)

    if filtered_tasks:
        print(f"\n找到{len(filtered_tasks)}个包含'{keyword}'的任务；")
        check_task_status(filtered_tasks)
    else:
        print(f"\n没有找到包含{keyword}的任务")


# 示例：检查所有与水体掩膜相关的任务
print("=" * 50)
print("检查水体掩膜相关任务：")
check_task_by_description('Water_Mask')

# 示例：检查所有与MNDWI相关的任务
print("=" * 50)
print("检查MNDWI相关任务：")
check_task_by_description('MNDWI')

