import React from 'react';

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || 'Unexpected error' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#F0F2F5] flex items-center justify-center p-4">
          <div className="bg-white border border-gray-300 rounded-xl p-5 max-w-md w-full text-center space-y-3">
            <h2 className="text-lg font-bold text-red-600">ऐप रीलोड करें</h2>
            <p className="text-sm text-gray-600">{this.state.message}</p>
            <button
              onClick={() => window.location.reload()}
              className="bg-[#1877F2] text-white font-bold px-4 py-2 rounded-lg text-sm"
            >
              रीलोड करें
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
