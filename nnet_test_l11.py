import pandas
import xgboost
import torch
import sklearn
from sklearn.model_selection import train_test_split

df = pandas.read_csv("StudentPerformanceFactors.csv")
print(df.head())

df = df.drop(columns=["Parental_Education_Level"])

x = df.drop(columns=["Exam_Score"])
y = df["Exam_Score"]


x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.2, random_state=2)




