import pandas
import xgboost
import torch
import sklearn
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.preprocessing import OneHotEncoder
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer

df = pandas.read_csv("StudentPerformanceFactors.csv")
print(df.head())

for col_name in df.columns:
    if df[col_name].dtype == "string":
        df[col_name] = df[col_name].factorize()[0]

#df = df.drop(columns=["Parental_Education_Level"])



x = df.drop(columns=["Exam_Score"])
y = df["Exam_Score"]




x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.2, random_state=2)

def train(layers=(), learning_rate=0.001, epochs=1000):
	model = MLPRegressor(
		hidden_layer_sizes=layers,
		max_iter = epochs,
		learning_rate_init=learning_rate,
	
	)
    
	model.fit(x_train, y_train)

	print(f"Test Score: {model.score(x_test, y_test)}")


def linreg():
	model = LinearRegression()
	model.fit(x_train, y_train)
	print(f"Linear Regression Score: {model.score(x_test, y_test)}")



train((11, 11), learning_rate=0.0001, epochs=5000)
linreg()

# 2. Separate features and target
x = df.drop(columns=["Exam_Score"])
y = df["Exam_Score"]
# 3. Identify categorical and numerical columns
categorical_cols = x.select_dtypes(include=["object", "string"]).columns.tolist()
numeric_cols = x.select_dtypes(include=["int64", "float64"]).columns.tolist()
# 4. Build preprocessing pipelines
numeric_transformer = Pipeline(steps=[
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler())
])
categorical_transformer = Pipeline(steps=[
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))
])
preprocessor = ColumnTransformer(
    transformers=[
        ("num", numeric_transformer, numeric_cols),
        ("cat", categorical_transformer, categorical_cols)
    ]
)
# 5. Split train/test
x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.2, random_state=42)
train((11, 11), learning_rate=0.0001, epochs=5000)
train((16,16,16), learning_rate=0.0001, epochs=5000)




